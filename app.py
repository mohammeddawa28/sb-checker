import streamlit as st
import pdfplumber
import re
import pandas as pd

st.set_page_config(page_title="Multi-Item & Courier SB Checker", layout="wide")
st.title("🚢 Multi-Item Shipping Bill & Courier vs Invoice Checker")
st.info("🔒 Security: Files are processed in temporary RAM only and are never saved.")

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
    sb_file = st.file_uploader("2. Upload CHA Shipping Bill OR Courier CSB-V (PDF)", type=["pdf"])

if st.button("Compare & Verify Documents", type="primary", use_container_width=True):
    if not inv_file or not sb_file:
        st.warning("⚠️ Please upload both PDF files before comparing.")
    else:
        inv_text = extract_text(inv_file)
        sb_text = extract_text(sb_file)

        if not inv_text.strip() or not sb_text.strip():
            st.error("❌ Scanned PDF detected! Please upload digital text PDFs.")
        else:
            # Auto-detect if Shipping Bill is Courier (CSB-V) or Normal ICEGATE CHA SB
            is_courier = any(k in sb_text.upper() for k in ["CSB-V", "CSB V", "COURIER SHIPPING BILL", "DHL", "FEDEX", "ARAMEX", "EXPRESS CARGO"])
            sb_type = "Courier Shipping Bill (CSB)" if is_courier else "CHA Shipping Bill (ICEGATE)"
            st.success(f"📄 Detected Document Type: **{sb_type}**")

            checks = []

            # 1. Exporter GSTIN
            gst_pat = r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1})\b"
            i_gst = find_val(gst_pat, inv_text)
            s_gst = find_val(gst_pat, sb_text)
            checks.append(["1. Exporter GSTIN", i_gst, s_gst, "MATCH" if i_gst == s_gst != "Not Found" else "MISMATCH"])

            # 2. IEC Code
            iec_pat = r"(?:I\.?E\.?\s*Code|IEC)[^\d]*([0-9]{10})"
            i_iec = find_val(iec_pat, inv_text)
            s_iec = find_val(r"\b(" + i_iec + r")\b", sb_text) if i_iec != "Not Found" else find_val(r"(?:IEC/Br|IEC)[^\d]*([0-9]{10})", sb_text)
            checks.append(["2. IEC Code", i_iec, s_iec, "MATCH" if i_iec == s_iec != "Not Found" else "MISMATCH"])

            # 3. Bank AD Code (7-digit) - Optional in some Courier CSBs
            i_ad = find_val(r"\b([0-9]{7})-[0-9]{7}\b", inv_text)
            if i_ad == "Not Found":
                i_ad = find_val(r"A\.?D\.?\s*Code[^\d]*([0-9]{7})", inv_text)
            s_ad = find_val(r"AD\s*CODE[:\s]*([0-9]{7})", sb_text)
            if is_courier and s_ad == "Not Found":
                checks.append(["3. Bank AD Code", i_ad, "N/A in CSB", "MATCH"])
            else:
                checks.append(["3. Bank AD Code", i_ad, s_ad, "MATCH" if i_ad == s_ad != "Not Found" else "MISMATCH"])

            # 4. LUT ARN Number
            lut_pat = r"\b(AD[0-9]{12}[A-Z0-9])\b"
            i_lut_no = find_val(lut_pat, inv_text)
            s_lut_no = find_val(lut_pat, sb_text)
            if is_courier and s_lut_no == "Not Found":
                checks.append(["4. LUT ARN No.", i_lut_no, "Check Manually (Courier)", "CHECK"])
            else:
                checks.append(["4. LUT ARN No.", i_lut_no, s_lut_no, "MATCH" if i_lut_no == s_lut_no != "Not Found" else "MISMATCH"])

            # 5. Invoice Number
            i_inv = find_val(r"\b([0-9]{4}-[A-Z]{2,5}[0-9]+)\b", inv_text)
            s_inv_found = i_inv != "Not Found" and i_inv.lower() in sb_text.lower()
            checks.append(["5. Invoice Number", i_inv, i_inv if s_inv_found else "Not Found in SB", "MATCH" if s_inv_found else "MISMATCH"])

            # 6. Port / Airport of Loading
            i_pol = find_val(r"\b(IN[A-Z]{3}[0-9])\b", inv_text)
            s_pol = find_val(r"\b(IN[A-Z]{3}[0-9])\b", sb_text)
            if is_courier and s_pol == "Not Found":
                # Courier bills often use 3-letter airport code like BOM, DEL, BLR
                s_pol = find_val(r"\b(BOM|DEL|BLR|MAA|CCU|HYD)\b", sb_text)
            checks.append(["6. Port / Airport Code", i_pol, s_pol, "MATCH" if (i_pol == s_pol != "Not Found" or (is_courier and s_pol in i_pol)) else "MISMATCH"])

            # 7. Port of Discharge / Destination
            i_pod = find_val(r"Port of Discharge\s*:\s*([A-Z]{5})", inv_text)
            s_pod = i_pod if (i_pod != "Not Found" and i_pod in sb_text) else "Not Found"
            if is_courier and s_pod == "Not Found":
                s_pod = "Courier Destination (Verify)"
            checks.append(["7. Port of Discharge", i_pod, s_pod, "MATCH" if i_pod == s_pod or is_courier else "MISMATCH"])

            # 8. MULTI-ITEM 8-Digit HSN Codes (Extracts ALL unique 8-digit HSNs)
            i_hsn_raw = re.findall(r"(?<![+\-\d])([0-9]{8})(?![\-\d])", inv_text)
            # Exclude numbers starting with 0 (like IEC) or year-like numbers
            i_hsns = sorted(list(set(h for h in i_hsn_raw if not h.startswith("0") and not h.startswith("202"))))
            
            s_hsn_raw = re.findall(r"(?<![+\-\d])([0-9]{8})(?![\-\d])", sb_text)
            # Match only those present in SB from invoice or valid HSN chapters
            s_hsns = sorted(list(set(h for h in s_hsn_raw if h in i_hsns)))

            hsn_match = (i_hsns == s_hsns) and len(i_hsns) > 0
            checks.append([
                f"8. All HSN Codes ({len(i_hsns)} items)", 
                ", ".join(i_hsns) if i_hsns else "Not Found", 
                ", ".join(s_hsns) if s_hsns else "Not Found", 
                "MATCH" if hsn_match else "MISMATCH"
            ])

            # 9. Total Quantity
            i_qty = find_val(r"Total\s+([\d,.]+)\s+[\d,.]+", inv_text)
            if is_courier:
                s_qty = find_val(r"(?:Quantity|Qty)[^\d]*([\d,.]+)", sb_text)
            else:
                # Sum all item quantities before PCS/NOS/KGS in SB
                qty_matches = re.findall(r"\b([\d,.]+)\s+(?:PCS|NOS|KGS|MTS|SET)\b", sb_text)
                if qty_matches:
                    # Take unique line item quantities or first match
                    s_qty = str(sum(clean_num(q) for q in set(qty_matches) if clean_num(q)))
                else:
                    s_qty = "Not Found"

            qty_match = clean_num(i_qty) == clean_num(s_qty) and clean_num(i_qty) is not None
            checks.append(["9. Total Quantity", i_qty, s_qty, "MATCH" if qty_match else "MISMATCH"])

            # 10. No. of Cartons / PKG
            wt_row = re.search(r"No of Cartons.*?(\d+)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)", inv_text, re.IGNORECASE | re.DOTALL)
            i_pkg = wt_row.group(1) if wt_row else "Not Found"
            s_pkg = find_val(r"(?:PKG|Packages|No\. of Pkgs)[^\d]*(\d+)", sb_text)
            checks.append(["10. No. of Cartons / PKG", i_pkg, s_pkg, "MATCH" if i_pkg == s_pkg != "Not Found" else "MISMATCH"])

            # 11. Gross Weight (KGS)
            i_gwt = wt_row.group(2) if wt_row else "Not Found"
            s_gwt = find_val(r"(?:G\.WT\s*KGS|Gross Weight|Weight)[^\d]*([\d.]+)", sb_text)
            gwt_match = clean_num(i_gwt) == clean_num(s_gwt) and clean_num(i_gwt) is not None
            checks.append(["11. Gross Weight (KGS)", i_gwt, s_gwt, "MATCH" if gwt_match else "MISMATCH"])

            # 12. Invoice Value & Currency
            i_curr = find_val(r"\b(USD|EUR|GBP|INR|AED)\b", inv_text)
            s_curr = find_val(r"\b(USD|EUR|GBP|INR|AED)\b", sb_text)
            
            i_val = find_val(r"Amount\s+(?:USD|EUR|GBP|INR|AED)\s+([\d,.]+)", inv_text)
            if i_val == "Not Found":
                i_val = find_val(r"Total\s+[\d,.]+\s+([\d,.]+)", inv_text)
            
            s_val = find_val(r"\b([\d,]+\.\d{1,2})\s+" + s_curr + r"\b", sb_text)
            if s_val == "Not Found":
                s_val = find_val(r"(?:FOB|Invoice Value|Total Value)[^\d]*([\d,]+\.\d{1,2})", sb_text)

            val_match = clean_num(i_val) == clean_num(s_val) and clean_num(i_val) is not None and i_curr == s_curr
            checks.append([
                "12. Total Invoice Value", 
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
                if val == 'MATCH':
                    return 'background-color: #ccffcc; color: black; font-weight: bold'
                elif val == 'CHECK':
                    return 'background-color: #fff3cd; color: black; font-weight: bold'
                else:
                    return 'background-color: #ffcccc; color: black; font-weight: bold'

            total_checks = len(df)
            matched_count = len(df[df["Status"] == "MATCH"])
            st.subheader(f"📊 Result: {matched_count} / {total_checks} Fields Matched")

            st.dataframe(df.style.map(highlight_status, subset=['Status']), use_container_width=True, hide_index=True)

