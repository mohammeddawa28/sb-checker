import streamlit as st
import pdfplumber
import re
import pandas as pd

st.set_page_config(page_title="Shipping Bill vs Sales Invoice Checker", layout="wide")
st.title("🚢 Shipping Bill vs Sales Invoice Checker")
st.write("Upload both digital PDF documents below to instantly verify and identify discrepancies.")

def extract_text(pdf_file):
    full_text = ""
    with pdfplumber.open(pdf_file) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                full_text += text + "\n"
    return full_text

def find_pattern(pattern, text):
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(1).strip() if match else "Not Found"

col1, col2 = st.columns(2)
with col1:
    inv_file = st.file_uploader("1. Upload Sales Invoice (PDF)", type=["pdf"])
with col2:
    sb_file = st.file_uploader("2. Upload Shipping Bill (PDF)", type=["pdf"])

if st.button("Compare Documents", type="primary", use_container_width=True):
    if not inv_file or not sb_file:
        st.warning("Please upload both PDF files before comparing.")
    else:
        inv_text = extract_text(inv_file)
        sb_text = extract_text(sb_file)

        if not inv_text.strip() or not sb_text.strip():
            st.error("Unable to extract text. This appears to be a scanned image; please upload original digital PDFs.")
        else:
            checks = []

            # 1. GSTIN Check
            gst_pattern = r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1})\b"
            inv_gst = find_pattern(gst_pattern, inv_text)
            sb_gst = find_pattern(gst_pattern, sb_text)
            checks.append(["GSTIN", inv_gst, sb_gst, "MATCH" if inv_gst == sb_gst and inv_gst != "Not Found" else "MISMATCH"])

            # 2. Port Code Check
            port_pattern = r"\b(IN[A-Z]{3}[0-9]{1})\b"
            inv_port = find_pattern(port_pattern, inv_text)
            sb_port = find_pattern(port_pattern, sb_text)
            checks.append(["Port Code", inv_port, sb_port, "MATCH" if inv_port == sb_port and inv_port != "Not Found" else "MISMATCH"])

            # 3. 8-Digit HSN Code Check
            inv_hsns = set(re.findall(r"\b([0-9]{8})\b", inv_text))
            sb_hsns = set(re.findall(r"\b([0-9]{8})\b", sb_text))
            common_hsn = inv_hsns.intersection(sb_hsns)
            checks.append([
                "8-Digit HSN Codes", 
                ", ".join(list(inv_hsns)[:5]) or "Not Found", 
                ", ".join(list(sb_hsns)[:5]) or "Not Found", 
                "MATCH" if common_hsn else "MISMATCH"
            ])

            # 4. Invoice Number Check
            inv_no = find_pattern(r"Invoice\s*(?:No|Number|#)[.:\s-]*([A-Z0-9\/-]+)", inv_text)
            sb_has_inv = "Found in SB" if (inv_no != "Not Found" and inv_no.lower() in sb_text.lower()) else "Not Found in SB"
            checks.append([
                "Invoice Number", 
                inv_no, 
                inv_no if sb_has_inv == "Found in SB" else "Missing / Mismatch", 
                "MATCH" if sb_has_inv == "Found in SB" else "MISMATCH"
            ])

            # 5. Currency Check
            curr_pattern = r"\b(USD|EUR|GBP|INR|AED)\b"
            inv_curr = find_pattern(curr_pattern, inv_text)
            sb_curr = find_pattern(curr_pattern, sb_text)
            checks.append(["Currency", inv_curr, sb_curr, "MATCH" if inv_curr == sb_curr and inv_curr != "Not Found" else "MISMATCH"])

            df = pd.DataFrame(checks, columns=["Field", "Sales Invoice", "Shipping Bill", "Status"])

            def highlight_status(val):
                color = '#ffcccc' if val == 'MISMATCH' else '#ccffcc'
                return f'background-color: {color}; color: black; font-weight: bold'

            st.subheader("Comparison Result")
            st.dataframe(df.style.map(highlight_status, subset=['Status']), use_container_width=True)

            with st.expander("📄 View Extracted Raw Text (For Verification)"):
                c1, c2 = st.columns(2)
                c1.text_area("Sales Invoice Text", inv_text, height=200)
                c2.text_area("Shipping Bill Text", sb_text, height=200)
