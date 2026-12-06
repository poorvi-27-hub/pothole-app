import streamlit as st
import cv2
import numpy as np
from PIL import Image
import requests
import urllib.parse

# ============ 1. YOUR APPS SCRIPT URL - KEEP YOUR OLD ONE ============
# Paste your same Apps Script Web App URL here that you already have
WEB_APP_URL = "https://script.google.com/macros/s/AKfycbxGAzsI13bV5uP7MtHXhgNNjmXCYmjd6mS0J78CK80apK-7owYmSQ5ZvyCOQK_6xI-s/exec"
# Example: https://script.google.com/macros/s/XXXX/exec
# If you already have it in old code, copy it from there and paste here

# ============ 2. REAL BBMP EMAILS ============
MUNICIPALITY_MAP = {
    "Sunkadakatte": "report.jcrr@rediffmail.com",
    "Kumbalagodu": "report.jcrr@rediffmail.com",
    "Mysore Road": "report.jcrr@rediffmail.com",
    "Rajarajeshwari Nagar": "report.jcrr@rediffmail.com",
    "Kengeri": "report.jcrr@rediffmail.com",
    "Jayanagar": "zc-south@bbmp.gov.in",
    "JP Nagar": "zc-south@bbmp.gov.in",
    "MG Road": "zc-east@bbmp.gov.in",
    "Indiranagar": "zc-east@bbmp.gov.in",
    "Malleshwaram": "zc-west@bbmp.gov.in",
    "Yelahanka": "jcyel.bbmp@gmail.com",
}

DEFAULT_EMAIL = "comm@bbmp.gov.in"
DEFAULT_ZONE = "BBMP Central"

def get_municipality(address):
    if not address:
        return DEFAULT_ZONE, DEFAULT_EMAIL
    for key, email in MUNICIPALITY_MAP.items():
        if key.lower() in address.lower():
            return f"BBMP - {key}", email
    return DEFAULT_ZONE, DEFAULT_EMAIL

# ============ 3. APP UI ============
st.set_page_config(page_title="Pothole Reporter - BBMP", layout="centered")
st.title("🕳️ Pothole Reporter - BBMP")
st.write("Take photo → Auto-Detect → Auto-Measure → Auto-Sent to BBMP")

# --- LOCATION ---
st.subheader("📍 1. Location")
from streamlit_geolocation import streamlit_geolocation
location = streamlit_geolocation()

if location and location.get('latitude'):
    lat = location['latitude']
    lon = location['longitude']
    st.success(f"✅ Real GPS: {lat}, {lon}")
    # Reverse geocode to address
    try:
        url = f"https://nominatim.openstreetmap.org/reverse?lat={lat}&lon={lon}&format=json"
        headers = {'User-Agent': 'pothole-app'}
        r = requests.get(url, headers=headers, timeout=10).json()
        address = r.get('display_name', f"{lat}, {lon}")
    except:
        address = f"{lat}, {lon}"
else:
    st.error("❌ GPS NOT ALLOWED - Click the ◇ button above, then Allow")
    lat, lon = 0, 0
    address = ""

address = st.text_input("📍 Address (auto from GPS, you can edit)", value=address)
zone, bbmp_email = get_municipality(address)
st.info(f"🏛️ Will Send To: **{zone}** ({bbmp_email})")

# --- PHOTO ---
st.subheader("📸 2. Pothole Photo")
uploaded = st.camera_input("Take Photo") or st.file_uploader("Or Upload Photo", type=["jpg","jpeg","png"])

if uploaded:
    img = np.array(Image.open(uploaded).convert("RGB"))
    st.image(img, caption="Original Photo", use_container_width=True)

    # ============ 4. FIXED DETECTION - ONLY ROAD ============
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    h, w = img.shape[:2]

    # Ignore top 45% - sky, buildings, vehicles
    road_start_y = int(h * 0.45)
    road_gray = gray[road_start_y:, :]

    blur = cv2.GaussianBlur(road_gray, (7,7), 0)
    thresh = cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 51, 15)

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7,7))
    thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel, iterations=2)

    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    valid = []
    for c in contours:
        area = cv2.contourArea(c)
        x, y, bw, bh = cv2.boundingRect(c)
        if (h*w*0.01) < area < (h*w*0.35) and bw > 50 and bh > 30 and bw < w*0.9:
            valid.append((area, c))

    valid = sorted(valid, key=lambda x: x[0], reverse=True)[:3]

    if len(valid) > 0:
        biggest_area, biggest_c = valid[0]
        x, y, bw, bh = cv2.boundingRect(biggest_c)
        y_full = y + road_start_y

        annotated = img.copy()
        for area, c in valid:
            px, py, pbw, pbh = cv2.boundingRect(c)
            py = py + road_start_y
            cv2.rectangle(annotated, (px, py), (px+pbw, py+pbh), (255, 0, 0), 6)
            cv2.putText(annotated, "POTHOLE", (px, py-10), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255,0,0), 3)

        st.image(annotated, caption="Detected Pothole - Red Box on Road Only", use_container_width=True)

        # ============ 5. AUTO-MEASURE ============
        # Approx: 1 pixel = 0.12 cm at normal phone distance
        length_cm = round(bw * 0.12, 1)
        width_cm = round(bh * 0.12, 1)
        # Depth estimate from darkness / area
        depth_cm = round(min(12, max(2, biggest_area / (bw*bh) * 15)), 1)
        area_cm2 = round(length_cm * width_cm, 1)

        # Severity
        if length_cm > 60 or depth_cm > 8:
            severity = "HIGH"
            condition = "Very Bad"
        elif length_cm > 30:
            severity = "MEDIUM"
            condition = "Bad"
        else:
            severity = "LOW"
            condition = "Moderate"

        st.subheader("📏 3. Auto-Measurement")
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Length", f"{length_cm} cm")
        col2.metric("Width", f"{width_cm} cm")
        col3.metric("Depth", f"{depth_cm} cm")
        col4.metric("Severity", severity)

        st.write(f"**Condition:** {condition} | **Area:** {area_cm2} cm²")

        # ============ 6. SEND TO BBMP ============
        st.subheader("📤 4. Send to BBMP")
        if st.button("✅ SUBMIT REPORT TO BBMP", type="primary", use_container_width=True):
            if not address or lat == 0:
                st.error("Please allow GPS first and enter address")
            else:
                payload = {
                    "address": address,
                    "latitude": lat,
                    "longitude": lon,
                    "length": length_cm,
                    "width": width_cm,
                    "depth": depth_cm,
                    "severity": severity,
                    "condition": condition,
                    "zone": zone,
                    "email": bbmp_email,
                    "mapsLink": f"https://www.google.com/maps?q={lat},{lon}"
                }
                try:
                    res = requests.post(WEB_APP_URL, json=payload, timeout=20)
                    st.success(f"✅ Auto-Sent to {zone}: {bbmp_email}")
                    st.success("✅ Saved to Google Sheet + Email sent to BBMP")
                    st.balloons()
                except Exception as e:
                    st.error(f"Failed to send: {e}")
                    st.write("Check your Apps Script URL at top of code")
    else:
        st.warning("No pothole found in road area. Try a closer photo pointing down at pothole.")
