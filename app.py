import streamlit as st
import pdfplumber
import re
import pandas as pd

st.set_page_config(page_title="Shipping Bill vs Invoice Checker", layout="wide")
st.title("🚢 Shipping Bill vs Custom Invoice Checker")
st.info("🔒 Privacy Note: Uploaded files are processed temporarily in memory and are never saved on any server.")

def extract_text(pdf_file):
    full_text = ""
    with pdfplumber.open(pdf_file) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                full_text += text + "\n"
    return full_text

def find_val(pattern, text):
    match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else "Not Found"

def clean_num(val):
    if not val or val == "Not Found":
        return None
    try:
        return float(val.replace(",", "").strip())
    except:
        return None

col1, col2 = st.columns(2)
with col1:
    inv_file = st.file_uploader("1. Upload Custom / Sales Invoice (PDF)", type=["pdf"])
with col2:
    sb_file = st.file_uploader("2. Upload Shipping Bill (PDF)", type=["pdf"])

if st.button("Compare & Verify Documents", type="primary", use_container_width=True):
    if not inv_file or not sb_file:
        st.warning("⚠️ Please upload both PDF files before comparing.")
    else:
        inv_text = extract_text(inv_file)
        sb_text = extract_text(sb_file)

        if not inv_text.strip() or not sb_text.strip():
            st.error("❌ Scanned PDF detected! Please upload digital text PDFs.")
        else:
            checks = []

            # 1. Exporter GSTIN
            gst_pat = r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1})\b"
            i_gst = find_val(gst_pat, inv_text)
            s_gst = find_val(gst_pat, sb_text)
            checks.append(["1. Exporter GSTIN", i_gst, s_gst, "MATCH" if i_gst == s_gst != "Not Found" else "MISMATCH"])

            # 2. IEC Code
            iec_pat = r"(?:I\.?E\.?\s*Code|IEC)[^\d]*([0-9]{10})"
            i_iec = find_val(iec_pat, inv_text)
            s_iec = find_val(r"IEC/Br\s*([0-9]{10})", sb_text)
            checks.append(["2. IEC Code", i_iec, s_iec, "MATCH" if i_iec == s_iec != "Not Found" else "MISMATCH"])

            # 3. Bank AD Code (7-digit)
            i_ad = find_val(r"\b([0-9]{7})-[0-9]{7}\b", inv_text)
            if i_ad == "Not Found":
                i_ad = find_val(r"A\.?D\.?\s*Code[^\d]*([0-9]{7})", inv_text)
            s_ad = find_val(r"AD\s*CODE[:\s]*([0-9]{7})", sb_text)
            checks.append(["3. Bank AD Code", i_ad, s_ad, "MATCH" if i_ad == s_ad != "Not Found" else "MISMATCH"])

            # 4. LUT ARN Number (Matches AD + 13 digits + 1 char anywhere in text)
            lut_pat = r"\b(AD[0-9]{13}[A-Z0-9])\b"
            i_lut_no = find_val(lut_pat, inv_text)
            s_lut_no = find_val(lut_pat, sb_text)
            checks.append(["4. LUT ARN No.", i_lut_no, s_lut_no, "MATCH" if i_lut_no == s_lut_no != "Not Found" else "MISMATCH"])

            # 5. Invoice Number (Looks for format like 2627-BME375)
            i_inv = find_val(r"\b([0-9]{4}-[A-Z]{2,5}[0-9]+)\b", inv_text)
            s_inv_found = i_inv != "Not Found" and i_inv.lower() in sb_text.lower()
            checks.append(["5. Invoice Number", i_inv, i_inv if s_inv_found else "Not Found in SB", "MATCH" if s_inv_found else "MISMATCH"])

            # 6. Port of Loading
            i_pol = find_val(r"\b(IN[A-Z]{3}[0-9])\b", inv_text)
            s_pol = find_val(r"\b(IN[A-Z]{3}[0-9])\b", sb_text)
            checks.append(["6. Port of Loading", i_pol, s_pol, "MATCH" if i_pol == s_pol != "Not Found" else "MISMATCH"])

            # 7. Port of Discharge
            i_pod = find_val(r"Port of Discharge\s*:\s*([A-Z]{5})", inv_text)
            s_pod = i_pod if (i_pod != "Not Found" and i_pod in sb_text) else "Not Found"
            checks.append(["7. Port of Discharge", i_pod, s_pod, "MATCH" if i_pod == s_pod != "Not Found" else "MISMATCH"])

            # 8. 8-Digit HSN Code (Ignores phone numbers with + or -)
            i_hsn_list = re.findall(r"(?<![+\-\d])([0-9]{8})(?![\-\d])", inv_text)
            # Filter out IEC-like numbers starting with 0 if needed, pick valid HSN
            valid_hsns = [h for h in i_hsn_list if not h.startswith("0")]
            i_hsn = valid_hsns[0] if valid_hsns else "Not Found"
            s_hsn = i_hsn if (i_hsn != "Not Found" and i_hsn in sb_text) else "Not Found"
            checks.append(["8. 8-Digit HSN Code", i_hsn, s_hsn, "MATCH" if i_hsn == s_hsn != "Not Found" else "MISMATCH"])

            # 9. Total Quantity (Matches Qty before PCS/UQC in SB, avoiding "5.")
            i_qty = find_val(r"Total\s+([\d,.]+)\s+[\d,.]+", inv_text)
            s_qty = find_val(r"\b([\d,.]+)\s+(?:PCS|NOS|KGS|MTS|SET)\b", sb_text)
            qty_match = clean_num(i_qty) == clean_num(s_qty) and clean_num(i_qty) is not None
            checks.append(["9. Total Quantity", i_qty, s_qty, "MATCH" if qty_match else "MISMATCH"])

            # 10. No. of Cartons / PKG
            i_pkg = find_val(r"Net Weight\s+(\d+)\s+\d+\s+\d+", inv_text)
            s_pkg = find_val(r"PKG\s+(\d+)", sb_text)
            checks.append(["10. No. of Cartons / PKG", i_pkg, s_pkg, "MATCH" if i_pkg == s_pkg != "Not Found" else "MISMATCH"])

            # 11. Gross Weight (KGS)
            i_gwt = find_val(r"Net Weight\s+\d+\s+(\d+)\s+\d+", inv_text)
            s_gwt = find_val(r"G\.WT\s+KGS\s+(\d+)", sb_text)
            checks.append(["11. Gross Weight (KGS)", i_gwt, s_gwt, "MATCH" if i_gwt == s_gwt != "Not Found" else "MISMATCH"])

            # 12. Invoice Value & Currency (Matches decimal value before USD in SB, avoiding "2.")
            i_curr = find_val(r"\b(USD|EUR|GBP|INR|AED)\b", inv_text)
            s_curr = find_val(r"\b(USD|EUR|GBP|INR|AED)\b", sb_text)
            
            i_val = find_val(r"Amount\s+(?:USD|EUR|GBP|INR|AED)\s+([\d,.]+)", inv_text)
            s_val = find_val(r"\b([\d,]+\.\d{1,2})\s+" + s_curr + r"\b", sb_text)

            val_match = clean_num(i_val) == clean_num(s_val) and clean_num(i_val) is not None and i_curr == s_curr
            checks.append([
                "12. Invoice Value & Currency", 
                f"{i_val} {i_curr}", 
                f"{s_val} {s_curr}", 
                "MATCH" if val_match else "MISMATCH"
            ])

            # 13. GST / LUT Status
            i_tax = "LUT (Without IGST)" if "LETTER OF UNDERTAKING" in inv_text.upper() else "With IGST"
            s_tax = "LUT (Without IGST)" if "LUT" in sb_text.upper() else "With IGST"
            checks.append(["13. GST / LUT Status", i_tax, s_tax, "MATCH" if i_tax == s_tax else "MISMATCH"])

            df = pd.DataFrame(checks, columns=["Check Parameter", "Custom Invoice", "Shipping Bill", "Status"])

            def highlight_status(val):
                color = '#ccffcc' if val == 'MATCH' else '#ffcccc'
                return f'background-color: {color}; color: black; font-weight: bold'

            total_checks = len(df)
            matched_count = len(df[df["Status"] == "MATCH"])
            st.subheader(f"📊 Result: {matched_count} / {total_checks} Fields Matched")

            st.dataframe(df.style.map(highlight_status, subset=['Status']), use_container_width=True, hide_index=True)

            with st.expander("🔍 View Extracted Raw Text (For Debugging)"):
                c1, c2 = st.columns(2)
                c1.text_area("Custom Invoice Text", inv_text, height=250)
                c2.text_area("Shipping Bill Text", sb_text, height=250)

