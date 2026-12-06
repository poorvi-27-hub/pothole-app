import streamlit as st
import cv2
import numpy as np
from PIL import Image
import pandas as pd
import datetime
import requests

MUNICIPALITY_WEBHOOK = "https://script.google.com/macros/s/AKfycbxGAzsI13bV5uP7MtHXhgNNjmXCYmjd6mS0J78CK80apK-7owYmSQ5ZvyCOQK_6xI-s/exec"

# --- AUTO MUNICIPALITY MAP ---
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
st.write("Report a pothole. No account needed. Location will be auto-captured if you allow it.")

# --- 1. LOCATION FIRST ---
st.subheader("📍 1. Location")
from streamlit_geolocation import streamlit_geolocation

location_data = streamlit_geolocation()
lat = None
lon = None
address = ""

if location_data and location_data.get("latitude"):
    lat = location_data["latitude"]
    lon = location_data["longitude"]
    st.success(f"GPS Found: {lat}, {lon}")
else:
    st.warning("GPS not allowed / blocked. Using fallback: Bengaluru")
    try:
        r = requests.get("https://ipapi.co/json/", timeout=5).json()
        lat = r.get("latitude", 12.9716)
        lon = r.get("longitude", 77.5946)
    except:
        lat = 12.9716
        lon = 77.5946

# Get address from Lat/Lon
try:
    from geopy.geocoders import Nominatim
    geolocator = Nominatim(user_agent="pothole_app")
    loc_info = geolocator.reverse(f"{lat}, {lon}", timeout=10)
    address = loc_info.address if loc_info else f"{lat}, {lon}"
except:
    address = f"{lat}, {lon}"

st.write(f"**Address:** {address}")
maps_link = f"https://maps.google.com/?q={lat},{lon}"
st.write(f"[📍 Open in Google Maps]({maps_link})")

# Auto-detect municipality
municipality_email, matched_area = get_municipality_email(address)
st.info(f"🏛️ This pothole belongs to: **{matched_area}** → {municipality_email}")

# --- 2. PHOTO + DETECTION ---
st.subheader("📸 2. Pothole Photo")
photo = st.camera_input("Take photo of pothole") or st.file_uploader("Or upload photo", type=["jpg", "jpeg", "png"])

photo_url = ""
pothole_detected = False
if photo:
    image = Image.open(photo)
    st.image(image, caption="Uploaded Photo", use_column_width=True)
    img_array = np.array(image.convert("RGB"))
    gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    # Simple detection: if large dark contours found
    large_contours = [c for c in contours if cv2.contourArea(c) > 2000]
    if len(large_contours) > 0:
        pothole_detected = True
        st.success("✅ Pothole Detected by AI")
    else:
        st.warning("⚠️ No clear pothole detected, but you can still report")
    photo_url = "Photo uploaded in app (check Streamlit)"

# --- 3. DETAILS ---
st.subheader("📏 3. Details")
col1, col2, col3 = st.columns(3)
with col1:
    length = st.number_input("Length (cm)", min_value=0, value=50)
with col2:
    width = st.number_input("Width (cm)", min_value=0, value=40)
with col3:
    depth = st.number_input("Depth (cm)", min_value=0, value=10)

road_name = st.text_input("Road / Landmark Name", value=address[:60])
user_name = st.text_input("Your Name (Optional)", value="Guest")
vehicle_no = st.text_input("Vehicle No (Optional)", value="")

# Danger + Road Quality Calculation
area_size = length * width
if depth >= 10 or area_size >= 5000:
    danger = "HIGH 🔴"
elif depth >= 5 or area_size >= 2000:
    danger = "MEDIUM 🟡"
else:
    danger = "LOW 🟢"

if danger == "HIGH 🔴":
    quality = "Very Bad"
elif danger == "MEDIUM 🟡":
    quality = "Bad"
else:
    quality = "Average"

st.write(f"**Danger Level:** {danger}")
st.write(f"**Road Quality:** {quality}")
st.write(f"**Details:** Length {length}cm, Width {width}cm, Depth {depth}cm")

auto_send = st.toggle("Auto-Send to Municipality", value=True)

# --- 4. SUBMIT ---
if st.button("🚀 SUBMIT REPORT", use_container_width=True):
    time_now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    details = f"Length {length}cm, Width {width}cm, Depth {depth}cm, Road: {road_name}, Photo: {photo_url}"

    if auto_send:
        payload = {
            "time": time_now,
            "location": address,
            "maps": maps_link,
            "danger": danger,
            "quality": quality,
            "details": details,
            "latitude": lat,
            "longitude": lon,
            "road": road_name,
            "name": user_name,
            "vehicle_no": vehicle_no,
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
    else:
        st.info("Auto-Send is OFF. Report not sent to municipality.")
        st.write(payload)
