import streamlit as st
import fitz  # PyMuPDF
from PIL import Image
from io import BytesIO
import re

st.set_page_config(
    page_title="HPC Agenda/Minutes Section 10 Extractor",
    page_icon="🖼️",
    layout="centered"
)

st.title("🖼️ Parish Council Section 10 to JPEG")
st.write("Extracts the opening summary pages and dynamically locates Section 10 via body scan, combining them into a single downloadable JPEG.")

uploaded_file = st.file_uploader(
    "Upload Parish Council PDF (Agenda or Minutes)",
    type=["pdf"],
    accept_multiple_files=False
)

def find_section_10_pages(doc, summary_page_count):
    """
    Scans the body pages (starting after summary_page_count) to locate Section 10
    and stops when Section 11 begins.
    """
    total_pages = len(doc)
    start_page = None
    end_page = None

    # Matches '10\nConsideration of Mid Devon...' (Agenda) or '259-10 Consideration...' (Minutes)
    sec_10_pattern = re.compile(r'(?:^|\n)(?:\d+-)?10\s+Consideration of Mid Devon', re.IGNORECASE)
    # Matches '11\nConsideration of Mid Devon...' or '259-11...' / '253-11...'
    sec_11_pattern = re.compile(r'(?:^|\n)(?:\d+-)?11\s+Consideration of Mid Devon', re.IGNORECASE)

    # Start scanning immediately after the opening summary pages
    scan_start = min(summary_page_count, total_pages)

    for page_num in range(scan_start, total_pages):
        text = doc[page_num].get_text("text")

        if start_page is None and sec_10_pattern.search(text):
            start_page = page_num
        elif start_page is not None and sec_11_pattern.search(text):
            # Check if Section 11 starts at the top of a new page (Agenda layout)
            # or mid-page (Minutes layout)
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            first_lines = " ".join(lines[:4])
            if re.match(r'^(?:Item\b|(?:\d+-)?11\b)', first_lines, re.IGNORECASE):
                end_page = page_num - 1
            else:
                end_page = page_num
            break

    if start_page is not None:
        end_page = end_page if end_page is not None else total_pages - 1
        return list(range(start_page, end_page + 1))

    return []

if uploaded_file:
    # Peek at total pages so we can cap the number_input safely
    pdf_bytes = uploaded_file.read()
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total_pages = len(doc)

    st.success(f"Uploaded: **{uploaded_file.name}** ({total_pages} pages)")

    # Selector for number of summary pages at the start (defaults to 2)
    default_summary = min(2, total_pages)
    summary_pages = st.number_input(
        "Number of opening summary pages to include (and skip when scanning for Section 10):",
        min_value=1,
        max_value=max(1, total_pages),
        value=default_summary,
        step=1
    )

    if st.button("🚀 Extract & Convert to JPEG", type="primary", use_container_width=True):
        with st.spinner("Scanning body pages and rendering JPEG..."):
            # 1. Include the chosen number of opening summary pages (0-based indices)
            target_indices = list(range(summary_pages))

            # 2. Scan the remaining body pages for Section 10
            sec_10_indices = find_section_10_pages(doc, summary_pages)

            if not sec_10_indices:
                st.warning(
                    f"Could not detect Section 10 after page {summary_pages}. "
                    f"Extracting the first {summary_pages} page(s) only."
                )
            else:
                for idx in sec_10_indices:
                    if idx not in target_indices:
                        target_indices.append(idx)

            human_pages = [i + 1 for i in target_indices]
            st.info(f"**Pages extracted:** {human_pages}")

            # 3. Render target pages to PIL Images
            images = []
            matrix = fitz.Matrix(2.0, 2.0)  # 2.0x zoom (~144 DPI) for crisp text

            for idx in target_indices:
                page = doc[idx]
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                images.append(img)

            # 4. Stitch images vertically into one tall JPEG
            max_width = max(img.width for img in images)
            total_height = sum(img.height for img in images)

            stitched_image = Image.new("RGB", (max_width, total_height), (255, 255, 255))
            current_y = 0
            for img in images:
                stitched_image.paste(img, (0, current_y))
                current_y += img.height

            # 5. Save to memory buffer as JPEG
            output = BytesIO()
            stitched_image.save(output, format="JPEG", quality=90)
            output.seek(0)

            base_name = uploaded_file.name.rsplit(".", 1)[0]
            out_filename = f"{base_name}_Sec10.jpg"

            st.success(f"Combined {len(target_indices)} pages into **{out_filename}**!")
            st.image(stitched_image, caption="Preview of Combined JPEG", use_container_width=True)

            st.download_button(
                label="⬇️ Download JPEG",
                data=output,
                file_name=out_filename,
                mime="image/jpeg",
                use_container_width=True
            )
else:
    st.info("Please upload a PDF file to begin.")
