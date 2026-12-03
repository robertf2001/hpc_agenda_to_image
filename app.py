import streamlit as st
import fitz  # PyMuPDF
from PIL import Image
from io import BytesIO
import re

st.set_page_config(
    page_title="HPC Section 10 Clean JPEG Extractor",
    page_icon="🖼️",
    layout="centered"
)

st.title("🖼️ Parish Council Section 10 to JPEG")
st.write("Extracts the opening summary table seamlessly, strips page footers/lines, and isolates Section 10 into a single downloadable JPEG.")

uploaded_file = st.file_uploader(
    "Upload Parish Council PDF (Agenda or Minutes)",
    type=["pdf"],
    accept_multiple_files=False
)

def get_footer_cutoff_y(page):
    """
    Finds the Y-coordinate just above the 'P a g e' / 'Page XXX' footer and its horizontal rule.
    Returns None if no footer is found.
    """
    footer_y = None
    # Search text blocks for 'P a g e' (spaced) or 'Page 789'
    for block in page.get_text("blocks"):
        # block = (x0, y0, x1, y1, text, block_no, block_type)
        if block[6] == 0:  # text block
            text = block[4].strip()
            if re.search(r'(?:P\s*a\s*g\s*e|^Page\s+\d+)', text, re.IGNORECASE):
                if footer_y is None or block[1] < footer_y:
                    footer_y = block[1]

    if footer_y is not None:
        # Step up 12 points above the text to cleanly cut off the horizontal line above '1 | P a g e'
        return max(0.0, footer_y - 12.0)
    return None

def get_content_bounds_y(page):
    """
    Finds the top-most and bottom-most Y-coordinates of actual text/table content
    above the footer so excess top/bottom whitespace can be trimmed.
    """
    footer_cutoff = get_footer_cutoff_y(page)
    max_y = footer_cutoff if footer_cutoff is not None else page.rect.height

    top_y = page.rect.height
    bottom_y = 0.0
    found = False

    for block in page.get_text("blocks"):
        if block[6] == 0 and block[4].strip():
            # Ignore blocks that belong to the footer
            if footer_cutoff is not None and block[1] >= footer_cutoff:
                continue
            top_y = min(top_y, block[1])
            bottom_y = max(bottom_y, block[3])
            found = True

    if not found:
        return 0.0, max_y

    return max(0.0, top_y - 4.0), min(max_y, bottom_y + 4.0)

def find_heading_y(page, pattern):
    """
    Scans text blocks on a page for a regex pattern and returns the top Y-coordinate
    of the matching block (or any 'Item / Report / Pages' header block right above it).
    """
    blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]
    blocks.sort(key=lambda b: b[1])  # Sort top-to-bottom

    for i, block in enumerate(blocks):
        if pattern.search(block[4]):
            target_y = block[1]
            # Check up to 3 preceding blocks in case an Agenda 'Item | Report | Pages' box sits right above it
            for prev_idx in range(max(0, i - 3), i):
                prev_text = blocks[prev_idx][4].strip()
                if re.search(r'^(?:Item|Report|Pages|HALBERTON PARISH COUNCIL)$', prev_text, re.IGNORECASE):
                    target_y = min(target_y, blocks[prev_idx][1])
            return max(0.0, target_y - 6.0)
    return None

def extract_cropped_clips(doc, summary_page_count):
    """
    Builds a list of (page_index, fitz.Rect) clips:
    - Summary pages: stitched seamlessly with footers, lines, and inter-page whitespace removed.
    - Section 10 pages: cropped strictly from Section 10's start to just before Section 11's start.
    """
    total_pages = len(doc)
    clips = []

    # 1. Process Summary Pages (e.g., Pages 1 and 2)
    num_summary = min(summary_page_count, total_pages)
    for i in range(num_summary):
        page = doc[i]
        top_y, bottom_y = get_content_bounds_y(page)

        # Keep top margin on Page 1; trim top whitespace on Page 2+ so the table joins continuously
        clip_y0 = 0.0 if i == 0 else top_y
        # Trim bottom whitespace & footer on intermediate summary pages; keep small bottom pad on final summary page
        clip_y1 = bottom_y if i < num_summary - 1 else min(page.rect.height, bottom_y + 12.0)

        if clip_y1 > clip_y0:
            clips.append((i, fitz.Rect(0, clip_y0, page.rect.width, clip_y1)))

    # 2. Scan Body Pages (after summary_page_count) for Section 10 and Section 11
    sec_10_pattern = re.compile(r'(?:^|\n|\b)(?:\d+-)?10\s+Consideration of Mid Devon', re.IGNORECASE)
    sec_11_pattern = re.compile(r'(?:^|\n|\b)(?:\d+-)?11\s+Consideration of Mid Devon', re.IGNORECASE)

    in_sec_10 = False
    for page_num in range(num_summary, total_pages):
        page = doc[page_num]
        sec_10_y = find_heading_y(page, sec_10_pattern)
        sec_11_y = find_heading_y(page, sec_11_pattern)

        if not in_sec_10 and sec_10_y is not None:
            in_sec_10 = True
            top_y, bottom_y = get_content_bounds_y(page)
            # If Section 10 starts near the top of the page, include the top header; otherwise crop to Section 10
            clip_y0 = 0.0 if sec_10_y < 140 else sec_10_y
            clip_y1 = sec_11_y if sec_11_y is not None else bottom_y

            if clip_y1 > clip_y0 + 10:
                clips.append((page_num, fitz.Rect(0, clip_y0, page.rect.width, clip_y1)))

            if sec_11_y is not None:
                break

        elif in_sec_10:
            top_y, bottom_y = get_content_bounds_y(page)
            if sec_11_y is not None:
                # Section 11 starts on this page: crop strictly ABOVE Section 11 and its header
                if sec_11_y > top_y + 10:
                    clips.append((page_num, fitz.Rect(0, top_y, page.rect.width, sec_11_y)))
                # If sec_11_y is at the top of the page, nothing from this page is added
                break
            else:
                # Continuation page of Section 10: trim top margin & footer so it flows cleanly
                if bottom_y > top_y + 10:
                    clips.append((page_num, fitz.Rect(0, top_y, page.rect.width, bottom_y)))

    return clips

if uploaded_file:
    pdf_bytes = uploaded_file.read()
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total_pages = len(doc)

    st.success(f"Uploaded: **{uploaded_file.name}** ({total_pages} pages)")

    default_summary = min(2, total_pages)
    summary_pages = st.number_input(
        "Number of opening summary pages to include (and skip when scanning for Section 10):",
        min_value=1,
        max_value=max(1, total_pages),
        value=default_summary,
        step=1
    )

    if st.button("🚀 Extract & Convert to JPEG", type="primary", use_container_width=True):
        with st.spinner("Cropping footers, joining table, and isolating Section 10..."):
            clips = extract_cropped_clips(doc, summary_pages)

            extracted_page_nums = sorted(list({p_idx + 1 for p_idx, _ in clips}))
            if len(extracted_page_nums) <= summary_pages:
                st.warning(f"Section 10 was not detected after page {summary_pages}. Only summary pages were extracted.")
            else:
                st.info(f"**Source pages used:** {extracted_page_nums} *(footers, lines, gaps, and Section 11 stripped)*")

            # Render each cropped region to a PIL Image
            images = []
            matrix = fitz.Matrix(2.0, 2.0)  # 2.0x zoom (~144 DPI)

            for page_idx, rect in clips:
                page = doc[page_idx]
                pix = page.get_pixmap(matrix=matrix, clip=rect, alpha=False)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                images.append(img)

            # Stitch cropped images vertically
            max_width = max(img.width for img in images)
            total_height = sum(img.height for img in images)

            stitched_image = Image.new("RGB", (max_width, total_height), (255, 255, 255))
            current_y = 0
            for img in images:
                stitched_image.paste(img, (0, current_y))
                current_y += img.height

            # Save to memory buffer as JPEG
            output = BytesIO()
            stitched_image.save(output, format="JPEG", quality=90)
            output.seek(0)

            base_name = uploaded_file.name.rsplit(".", 1)[0]
            out_filename = f"{base_name}_Sec10.jpg"

            st.success(f"Successfully generated **{out_filename}**!")
            st.image(stitched_image, caption="Preview of Clean Combined JPEG", use_container_width=True)

            st.download_button(
                label="⬇️ Download JPEG",
                data=output,
                file_name=out_filename,
                mime="image/jpeg",
                use_container_width=True
            )
else:
    st.info("Please upload a PDF file to begin.")
