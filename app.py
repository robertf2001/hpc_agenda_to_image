import streamlit as st
import fitz  # PyMuPDF
from PIL import Image
from io import BytesIO
import re

st.set_page_config(
    page_title="PDF Section to JPEG Extractor",
    page_icon="🖼️",
    layout="centered"
)

st.title("🖼️ PDF Section to JPEG Extractor")
st.write("Upload a Parish Council minutes PDF to combine the first two pages and Section 10 into a single downloadable JPEG.")

uploaded_file = st.file_uploader(
    "Upload PDF file",
    type=["pdf"],
    accept_multiple_files=False
)

def find_section_10_pages(doc):
    """Scans the PDF for section 10 (e.g., '259-10') and returns the page indices it spans."""
    start_page = None
    end_page = None
    
    # Matches patterns like '259-10' or '10 ' at the start of a section heading
    sec_10_pattern = re.compile(r'(?:^|\n)(?:\d+-)?10\s+[A-Z]')
    # Matches the start of section 11 (e.g., '259-11' or '253-11')
    sec_11_pattern = re.compile(r'(?:^|\n)(?:\d+-)?11\s+[A-Z]')

    for page_num in range(len(doc)):
        text = doc[page_num].get_text("text")
        if start_page is None and sec_10_pattern.search(text):
            start_page = page_num
        if start_page is not None and sec_11_pattern.search(text):
            end_page = page_num
            break

    if start_page is not None:
        # If section 11 wasn't found, assume section 10 goes to the end of the document
        end_page = end_page if end_page is not None else len(doc) - 1
        return list(range(start_page, end_page + 1))
    return []

if uploaded_file:
    st.success(f"Uploaded: **{uploaded_file.name}**")
    
    if st.button("🚀 Extract & Convert to JPEG", type="primary", use_container_width=True):
        with st.spinner("Processing PDF pages..."):
            # Load PDF into PyMuPDF
            pdf_bytes = uploaded_file.read()
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            total_pages = len(doc)

            if total_pages < 2:
                st.error("The uploaded PDF has fewer than 2 pages.")
            else:
                # 1. Get indices for the first two pages (0 and 1)
                target_indices = [0, 1]

                # 2. Find indices for Section 10
                sec_10_indices = find_section_10_pages(doc)
                
                if not sec_10_indices:
                    st.warning("Could not automatically detect Section 10. Only the first two pages will be extracted.")
                else:
                    # Combine indices while preserving order and removing duplicates
                    for idx in sec_10_indices:
                        if idx not in target_indices:
                            target_indices.append(idx)

                st.info(f"Extracting PDF pages: {[i + 1 for i in target_indices]}")

                # 3. Render target pages to PIL Images
                images = []
                dpi_zoom = 2.0  # 2.0x zoom (~144 DPI) for crisp, readable text
                matrix = fitz.Matrix(dpi_zoom, dpi_zoom)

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

                st.success(f"Successfully combined {len(target_indices)} pages into a single JPEG!")

                # Preview the generated image
                st.image(stitched_image, caption="Generated JPEG Preview", use_container_width=True)

                # Download button
                st.download_button(
                    label="⬇️ Download Combined JPEG",
                    data=output,
                    file_name="extracted_minutes_sec10.jpg",
                    mime="image/jpeg",
                    use_container_width=True
                )
else:
    st.info("Please upload a PDF file to begin.")
