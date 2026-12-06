import streamlit as st
import cv2
import numpy as np
from PIL import Image
import requests

# ============ 1. YOUR APPS SCRIPT URL - KEEP YOUR OLD ONE ============
WEB_APP_URL = "https://script.google.com/macros/s/AKfycbxGAzsI13bV5uP7MtHXhgNNjmXCYmjd6mS0J78CK80apK-7owYmSQ5ZvyCOQK_6xI-s/exec"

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

def color_for_quality(q):
    if q >= 70: return "green"
    if q >= 40: return "orange"
    return "red"

def color_for_danger(d):
    if d >= 70: return "red"
    if d >= 40: return "orange"
    return "green"

# ============ 3. APP UI ============
st.set_page_config(page_title="Pothole Reporter - BBMP", layout="centered")
st.title("🕳️ Pothole Reporter - BBMP")
st.write("Take photo → Auto-Detect Whole Pothole → Road Quality + Danger % → Auto-Sent to BBMP")

# --- LOCATION ---
st.subheader("📍 1. Location")
from streamlit_geolocation import streamlit_geolocation
location = streamlit_geolocation()

if location and location.get('latitude'):
    lat = location['latitude']
    lon = location['longitude']
    st.success(f"✅ Real GPS: {lat}, {lon}")
    try:
        url = f"https://nominatim.openstreetmap.org/reverse?lat={lat}&lon={lon}&format=json"
        r = requests.get(url, headers={'User-Agent': 'pothole-app'}, timeout=10).json()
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

    # ============ 4. UPGRADED DETECTION - ONE BIG BOX FOR WHOLE POTHOLE ============
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    h, w = img.shape[:2]

    # Only road: ignore top 35% (sky, buildings, cars, auto)
    road_start_y = int(h * 0.35)
    road_gray = gray[road_start_y:, :]
    road_h, road_w = road_gray.shape

    blur = cv2.GaussianBlur(road_gray, (7,7), 0)
    thresh = cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 51, 15)

    # BIG FIX: Merge nearby broken pieces into ONE pothole
    # Large kernel + many iterations = small cracks join together
    big_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31,31))
    merged = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, big_kernel, iterations=3)
    merged = cv2.dilate(merged, big_kernel, iterations=2)

    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    # Keep only real pothole-size contours, drop tiny noise and huge whole-road
    candidates = []
    for c in contours:
        area = cv2.contourArea(c)
        x, y, bw, bh = cv2.boundingRect(c)
        if (road_h*road_w*0.02) < area < (road_h*road_w*0.85) and bw > 80 and bh > 50:
            candidates.append((area, x, y, bw, bh))

    if len(candidates) > 0:
        # Take ALL candidates and make ONE UNION BOX - covers whole damaged area
        candidates = sorted(candidates, key=lambda x: x[0], reverse=True)
        # If there are multiple pieces, merge their boxes
        x1 = min([c[1] for c in candidates])
        y1 = min([c[2] for c in candidates])
        x2 = max([c[1]+c[3] for c in candidates])
        y2 = max([c[2]+c[4] for c in candidates])

        # Add padding so box doesn't cut the edge of pothole
        pad_x = int(w * 0.03)
        pad_y = int(h * 0.03)
        x1 = max(0, x1 - pad_x)
        y1 = max(0, y1 - pad_y)
        x2 = min(w, x2 + pad_x)
        y2 = min(road_start_y + road_h, y2 + road_start_y + pad_y)
        y1_full = y1 + road_start_y

        bw_final = x2 - x1
        bh_final = y2 - y1_full
        total_pothole_area = sum([c[0] for c in candidates])

        # ============ 5. AUTO-MEASURE + ROAD QUALITY % + DANGER % ============
        length_cm = round(bw_final * 0.12, 1)
        width_cm = round(bh_final * 0.12, 1)
        # Depth from how dark / how much area is damaged
        damage_ratio = total_pothole_area / (road_h * road_w)  # 0 to 1
        depth_cm = round(min(12, max(2, damage_ratio * 45 + 2)), 1)
        area_cm2 = round(length_cm * width_cm, 1)

        # DANGER %: bigger + deeper = more dangerous
        danger = (length_cm * 0.5) + (depth_cm * 6) + (damage_ratio * 100 * 0.4)
        danger_pct = int(max(5, min(98, danger)))

        # ROAD QUALITY %: 100 = perfect road, 0 = fully destroyed
        quality = 100 - danger_pct - (damage_ratio * 30)
        quality_pct = int(max(2, min(98, quality)))

        if danger_pct >= 70:
            severity = "HIGH"
            condition = "Very Bad"
        elif danger_pct >= 40:
            severity = "MEDIUM"
            condition = "Bad"
        else:
            severity = "LOW"
            condition = "Moderate"

        # --- Draw ONE BIG BOX + Coloured Labels ON PHOTO ---
        annotated = img.copy()
        cv2.rectangle(annotated, (x1, y1_full), (x2, y2), (255, 0, 0), 8)
        # Red label background for POTHOLE
        cv2.rectangle(annotated, (x1, y1_full-55), (x1+320, y1_full), (255,0,0), -1)
        cv2.putText(annotated, "POTHOLE", (x1+10, y1_full-12), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255,255,255), 3)
        # Danger label
        cv2.rectangle(annotated, (x1, y2), (x1+450, y2+55), (0,0,255), -1)
        cv2.putText(annotated, f"DANGER {danger_pct}%", (x1+10, y2+40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255,255,255), 2)
        # Quality label
        cv2.rectangle(annotated, (x1, y2+55), (x1+450, y2+110), (0,150,0), -1)
        cv2.putText(annotated, f"ROAD QUALITY {quality_pct}%", (x1+10, y2+95), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255,255,255), 2)

        st.image(annotated, caption="Detected - ONE BIG BOX for Whole Pothole", use_container_width=True)

        # ============ 6. SHOW MEASURE + % IN RESPECTIVE COLOURS ============
        st.subheader("📏 3. Auto-Measurement")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Length", f"{length_cm} cm")
        c2.metric("Width", f"{width_cm} cm")
        c3.metric("Depth", f"{depth_cm} cm")
        c4.metric("Severity", severity)

        st.subheader("📊 4. Road Quality & Danger")
        q_color = color_for_quality(quality_pct)
        d_color = color_for_danger(danger_pct)

        st.markdown(f"**🛣️ Road Quality: <span style='color:{q_color}; font-size:22px;'>{quality_pct}%</span>** — {condition}", unsafe_allow_html=True)
        st.progress(quality_pct / 100)
        if quality_pct >= 70:
            st.success(f"Road Quality is GOOD - {quality_pct}%")
        elif quality_pct >= 40:
            st.warning(f"Road Quality is AVERAGE - {quality_pct}%")
        else:
            st.error(f"Road Quality is VERY BAD - Only {quality_pct}% left")

        st.markdown(f"**⚠️ Danger: <span style='color:{d_color}; font-size:22px;'>{danger_pct}%</span>**", unsafe_allow_html=True)
        st.progress(danger_pct / 100)
        if danger_pct >= 70:
            st.error(f"🔴 HIGH DANGER - {danger_pct}% - Urgent Repair Needed")
        elif danger_pct >= 40:
            st.warning(f"🟡 MEDIUM DANGER - {danger_pct}%")
        else:
            st.success(f"🟢 LOW DANGER - {danger_pct}%")

        # ============ 7. SEND TO BBMP ============
        st.subheader("📤 5. Send to BBMP")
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
                    "roadQuality": quality_pct,
                    "danger": danger_pct,
                    "zone": zone,
                    "email": bbmp_email,
                    "mapsLink": f"https://www.google.com/maps?q={lat},{lon}"
                }
                try:
                    res = requests.post(WEB_APP_URL, json=payload, timeout=20)
                    st.success(f"✅ Auto-Sent to {zone}: {bbmp_email}")
                    st.success(f"✅ Saved: Quality {quality_pct}% | Danger {danger_pct}%")
                    st.balloons()
                except Exception as e:
                    st.error(f"Failed to send: {e}")
    else:
        st.warning("No pothole found. Try a closer photo pointing down at pothole.")
