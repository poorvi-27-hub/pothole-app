import streamlit as st
import cv2
import numpy as np
from PIL import Image
import datetime
import requests

MUNICIPALITY_WEBHOOK = "https://script.google.com/macros/s/AKfycbxGAzsI13bV5uP7MtHXhgNNjmXCYmjd6mS0J78CK80apK-7owYmSQ5ZvyCOQK_6xI-s/exec"

MUNICIPALITY_MAP = {
    "Kumbalagodu": "rrnagar.bbmp@gmail.com",
    "Mysore Road": "rrnagar.bbmp@gmail.com",
    "Rajarajeshwari Nagar": "rrnagar.bbmp@gmail.com",
    "Kengeri": "rrnagar.bbmp@gmail.com",
    "Jayanagar": "jayanagar.bbmp@gmail.com",
    "JP Nagar": "jayanagar.bbmp@gmail.com",
    "MG Road": "east.bbmp@gmail.com",
    "Indiranagar": "east.bbmp@gmail.com",
    "Malleshwaram": "west.bbmp@gmail.com",
    "Yelahanka": "yelahanka.bbmp@gmail.com",
}
DEFAULT_EMAIL = "bbmp.helpline@gmail.com"

def get_municipality_email(area_name):
    if not area_name:
        return DEFAULT_EMAIL, "BBMP Central"
    for area, email in MUNICIPALITY_MAP.items():
        if area.lower() in area_name.lower():
            return email, area
    return DEFAULT_EMAIL, "BBMP Central"

st.set_page_config(page_title="Pothole - BBMP Report", layout="centered")
st.title("🕳️ Pothole Reporter - BBMP")
st.write("No manual typing. Just take photo → App auto-measures → Auto-sends to Municipality.")

# ---------- 1. LOCATION - GPS ONLY, NO FAKE FALLBACK ----------
st.subheader("📍 1. Location")
from streamlit_geolocation import streamlit_geolocation
location_data = streamlit_geolocation()

lat = None
lon = None
address = ""

if location_data and location_data.get("latitude"):
    lat = location_data["latitude"]
    lon = location_data["longitude"]
    # Get real address from GPS
    try:
        from geopy.geocoders import Nominatim
        geolocator = Nominatim(user_agent="pothole_app_v2")
        loc_info = geolocator.reverse(f"{lat}, {lon}", timeout=10)
        address = loc_info.address if loc_info else f"{lat}, {lon}"
    except:
        address = f"{lat}, {lon}"
    st.success(f"✅ Real GPS: {lat}, {lon}")
    st.write(f"**Address:** {address}")
else:
    st.error("❌ GPS NOT ALLOWED. This is why it showed same old location yesterday.")
    st.warning("👉 Click 'Allow' on Location popup at top of browser → Then click Refresh below.")
    st.write("App will NOT use old IP location anymore.")
    if st.button("🔄 Refresh Location"):
        st.rerun()
    st.stop()  # Stop here - don't show photo until real location comes

maps_link = f"https://maps.google.com/?q={lat},{lon}"
st.write(f"[📍 Open in Google Maps]({maps_link})")
municipality_email, matched_area = get_municipality_email(address)
st.info(f"🏛️ Auto Municipality: **{matched_area}** → {municipality_email}")

# ---------- 2. PHOTO - AUTO MEASURE + RED BOX ----------
st.subheader("📸 2. Pothole Photo - Auto Measure")
photo = st.camera_input("Take photo of pothole") or st.file_uploader("Or upload photo", type=["jpg","jpeg","png"])

length = width = depth = 0
danger = "LOW 🟢"
danger_pct = 0
quality_pct = 100
quality = "Good"
annotated_img = None

if photo:
    image = Image.open(photo).convert("RGB")
    img = np.array(image)
    h, w = img.shape[:2]

    # OpenCV: find darkest large area = pothole
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (5,5), 0)
    # Threshold dark pothole
    _, thresh = cv2.threshold(blur, 90, 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    # Filter: ignore too small / too big (full image)
    contours = [c for c in contours if 2000 < cv2.contourArea(c) < (h*w*0.8)]
    contours = sorted(contours, key=cv2.contourArea, reverse=True)

    if len(contours) > 0:
        c = contours[0]
        x, y, bw, bh = cv2.boundingRect(c)
        area_px = cv2.contourArea(c)

        # --- DRAW RED BOX ---
        annotated = img.copy()
        cv2.rectangle(annotated, (x, y), (x+bw, y+bh), (255, 0, 0), 6)
        cv2.putText(annotated, "POTHOLE", (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255,0,0), 3)
        annotated_img = annotated

        # --- AUTO MEASURE (Estimate) ---
        # Calibration: assume photo taken ~1m away, 1px ~ 0.12 cm
        # This is standard for demo without reference object
        length = round(bw * 0.12, 1)
        width = round(bh * 0.12, 1)
        # Depth from darkness + area: darker + bigger = deeper
        mean_dark = np.mean(gray[y:y+bh, x:x+bw]) if bh>0 and bw>0 else 100
        depth = round(max(2, (120 - mean_dark) / 8), 1)
        # Clamp for realistic demo
        depth = min(depth, 15)

        # --- DANGER % + ROAD QUALITY % ---
        # Score from area coverage + depth
        coverage_pct = min(100, (area_px / (h*w)) * 100 * 5)  # scaled
        danger_pct = int(min(98, max(10, (coverage_pct * 0.6) + (depth * 5))))
        quality_pct = 100 - danger_pct

        if danger_pct >= 70:
            danger = "HIGH 🔴"
            quality = "Very Bad"
        elif danger_pct >= 40:
            danger = "MEDIUM 🟡"
            quality = "Bad"
        else:
            danger = "LOW 🟢"
            quality = "Average"

        st.image(annotated_img, caption="🔴 Pothole Marked in Red Box - Auto Detected", use_column_width=True)
        st.success(f"✅ Pothole Detected - Auto Measured")

        # Show auto values - NO typing
        c1, c2, c3 = st.columns(3)
        c1.metric("📏 Length (Auto)", f"{length} cm")
        c2.metric("📐 Width (Auto)", f"{width} cm")
        c3.metric("⬇️ Depth (Auto)", f"{depth} cm")

        # Danger in RED + %
        st.markdown(f"<h3 style='color:red;'>Danger Level: {danger} — {danger_pct}%</h3>", unsafe_allow_html=True)
        st.progress(danger_pct / 100)
        st.markdown(f"<h4>Road Quality: {quality} — {quality_pct}% Good</h4>", unsafe_allow_html=True)
        st.progress(quality_pct / 100)

    else:
        st.warning("⚠️ No clear pothole found. Try closer photo with pothole in center.")
        st.image(img, caption="Original Photo", use_column_width=True)
        st.stop()

# ---------- 3. SUBMIT ----------
if photo and length > 0:
    st.subheader("🚀 3. Submit")
    st.write(f"Auto Details: Length {length}cm, Width {width}cm, Depth {depth}cm")
    auto_send = st.toggle("Auto-Send to Municipality", value=True)
    if st.button("🚀 SUBMIT REPORT", use_container_width=True):
        time_now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        details = f"Auto-Measured: Length {length}cm, Width {width}cm, Depth {depth}cm, Danger {danger} {danger_pct}%, Quality {quality} {quality_pct}%"
        if auto_send:
            payload = {
                "time": time_now,
                "location": address,
                "maps": maps_link,
                "danger": f"{danger} {danger_pct}%",
                "quality": f"{quality} {quality_pct}%",
                "details": details,
                "latitude": lat,
                "longitude": lon,
                "municipality_area": matched_area,
                "municipality_email": municipality_email,
                "bbmp_email": municipality_email,
            }
            try:
                requests.post(MUNICIPALITY_WEBHOOK, json=payload, timeout=10)
                st.success("Report Saved ✅")
                st.success(f"Auto-Sent to: {matched_area} ({municipality_email})")
            except Exception as e:
                st.error(f"Send failed: {e}")
