"""Build real PDF, DOCX and TXT CV files for tests (generated, not downloaded)."""
import io

import pymupdf
from docx import Document

CV_TEXT = """Abhishek Kumar
Udaipur, Rajasthan, India | abhishek.sample@example.org

Professional Summary
Agriculture graduate working on agricultural carbon projects.

Work Experience
Area Coordinator, PANI Sansthan
Carbon Kisan Connect (CKC) Project | Jun 2023 - Present
- Onboarded farmers for an Improved Agricultural Land Management (IALM) carbon project under VM0042
- Promoted Direct Seeded Rice (DSR) and reduced tillage practices
- Supported MRV and GHG accounting through field data collection on KoboToolbox

Field Intern, Krishi Vigyan Kendra
Jan 2022 - May 2022
- Assisted with soil sampling and farmer trainings

Education
MBA, Manipal University (pursuing)
B.Sc. Agriculture, Maharana Pratap University of Agriculture and Technology, 2022

Skills
Farmer onboarding, Team coordination, Excel

Technical Interests
Biochar, ESG, Climate Finance
"""


def txt_bytes() -> bytes:
    return CV_TEXT.encode()


def pdf_bytes(text: str = CV_TEXT) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), text, fontsize=9)
    out = doc.tobytes()
    doc.close()
    return out


def docx_bytes(text: str = CV_TEXT) -> bytes:
    d = Document()
    for line in text.split("\n"):
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
