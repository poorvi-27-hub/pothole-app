import streamlit as st
import cv2
import numpy as np
from PIL import Image
import pandas as pd
from datetime import datetime
import requests

MUNICIPALITY_WEBHOOK="https://script.google.com/macros/s/AKfycbx9e8IjvdkJOCfzRXJu0pVrz7mWl-uaBROfa7Ojy02RPwngPt84A3nlXB2ogL8Pk4hU/exec"
st.set_page_config(page_title="Pothole - BBMP Report")
st.title("🕳️ Pothole Detection for BBMP")

# ===== 1. LOCATION FIRST - AT TOP, ALWAYS VISIBLE =====
st.subheader("📍 1. Exact Location For BBMP")
try:
    from streamlit_geolocation import streamlit_geolocation
    loc = streamlit_geolocation()
    if loc and loc.get('latitude'):
        lat, lon = loc['latitude'], loc['longitude']
        st.session_state['lat'] = lat
        st.session_state['lon'] = lon
    else:
        # Fallback: IP location - works even if GPS blocked
        try:
            r = requests.get("https://ipapi.co/json/", timeout=5).json()
            lat, lon = float(r.get('latitude', 12.9716)), float(r.get('longitude', 77.5946))
            st.session_state['lat'] = lat
            st.session_state['lon'] = lon
        except:
            lat, lon = st.session_state.get('lat', 12.9716), st.session_state.get('lon', 12.9716)
except:
    lat, lon = 12.9716, 77.5946

# Get Address Name from Lat/Lon - So BBMP can read it
try:
    addr = requests.get(f"https://nominatim.openstreetmap.org/reverse?lat={lat}&lon={lon}&format=json", headers={"User-Agent":"pothole-app"}, timeout=5).json()
    address = addr.get('display_name', 'Bengaluru, Karnataka')
except:
    address = "Bengaluru, Karnataka"

maps_link = f"https://maps.google.com/?q={lat},{lon}"
st.success(f"📍 **{address}**")
st.write(f"Lat: `{lat:.6f}` | Lon: `{lon:.6f}`")
st.write(f"🔗 [👉 OPEN IN GOOGLE MAPS FOR BBMP]({maps_link})")
st.map(pd.DataFrame([{"lat": lat, "lon": lon}]))
st.caption("If location is wrong, click Allow Location in Chrome address bar > Reload. On phone it will be 100% exact.")

auto_send = st.toggle("✅ Auto-Send to Municipality", value=True)
MUNICIPALITY_WEBHOOK = ""https://script.google.com/macros/s/AKfycbx9e8IjvdkJOCfzRXJu0pVrz7mWl-uaBROfa7Ojy02RPwngPt84A3nlXB2ogL8Pk4hU/exec"

# ===== 2. PHOTO =====
st.subheader("📸 2. Pothole Photo")
uploaded = st.file_uploader("Upload Photo", type=["jpg","png","jpeg"])
camera = st.camera_input("Or Take Photo")
source = camera if camera is not None else uploaded

if source is not None:
    image = Image.open(source)
    st.image(image, caption="Your Photo", use_container_width=True)

    img = np.array(image.convert("RGB"))
    h_img, w_img, _ = img.shape
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5,5), 0), 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    px_to_cm = 350 / w_img
    result = img.copy()
    rows = []

    for i, c in enumerate(contours):
        area_px = cv2.contourArea(c)
        if area_px > 800:
            x,y,w,h = cv2.boundingRect(c)
            length = round(w * px_to_cm, 1)
            width = round(h * px_to_cm, 1)
            area = round(area_px * (px_to_cm**2), 1)
            roi = gray[y:y+h, x:x+w]
            darkness = 255 - np.mean(roi) if roi.size>0 else 0
            depth = round(min(15, max(1, darkness/10)), 1)
            danger = min(100, int((area/5000*50)+(depth/15*50)))
            color = (255,0,0) if danger>=70 else (255,165,0) if danger>=40 else (0,200,0)
            cv2.rectangle(result, (x,y), (x+w,y+h), color, 3)
            cv2.putText(result, f"DANGER {danger}%", (x, y-5), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
            rows.append({"Pothole": i+1, "Length (cm)": length, "Width (cm)": width, "Depth Est. (cm)": depth, "Danger %": danger})

    st.image(result, caption="Detection", use_container_width=True)

    if rows:
        df = pd.DataFrame(rows)
        road_quality = max(0, int(100 - (df["Length (cm)"].sum()*df["Width (cm)"].sum()/(350*200)*100) - df["Danger %"].mean()*0.3))
        max_danger = int(df["Danger %"].max())
        avg_depth = round(float(df['Depth Est. (cm)'].mean()),1)

        # ===== 3. DANGER BIG - FOR BBMP =====
        st.subheader("🚨 3. How Dangerous?")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("🔴 DANGER %", f"{max_danger}%")
        c2.metric("Road Quality", f"{road_quality}%")
        c3.metric("Avg Depth", f"{avg_depth} cm")
        c4.metric("Total Potholes", len(df))
        
        if max_danger >= 70:
            st.error(f"🚨 HIGH DANGER - {max_danger}% - NEEDS URGENT REPAIR! Risk of accident.")
        elif max_danger >= 40:
            st.warning(f"⚠️ MEDIUM DANGER - {max_danger}% - Repair Soon")
        else:
            st.success(f"✅ LOW DANGER - {max_danger}%")

        st.dataframe(df, use_container_width=True)

        # ===== 4. BBMP REPORT CARD =====
        st.subheader("🏛️ 4. BBMP Report - Copy This")
        report = f"""BBMP POTHOLE REPORT
Time: {datetime.now().strftime('%d %b %Y, %I:%M %p')}
EXACT LOCATION: {address}
Google Maps: {maps_link}
Lat: {lat:.6f}, Lon: {lon:.6f}
Total Potholes: {len(df)}
Max Danger: {max_danger}%
Road Quality: {road_quality}%
Avg Depth: {avg_depth} cm
Details: {rows}
"""
        st.code(report)
        st.link_button("📍 Open Location in Maps - Send to BBMP", maps_link)
        st.download_button("📥 Download Report CSV", df.to_csv(index=False), "bbmp_report.csv")

        if auto_send and MUNICIPALITY_WEBHOOK:
            try:
                requests.post(MUNICIPALITY_WEBHOOK, json={"time": str(datetime.now()), "location": address, "maps": maps_link, "lat": lat, "lon": lon, "danger": max_danger, "quality": road_quality, "details": str(rows)}, timeout=10)
                st.success("🏛️ ✅ Auto-Sent to Municipality Sheet!")
            except:
                st.info("Webhook not connected yet - use Download above")
        elif auto_send:
            st.info("Demo Mode: Add your Google Sheet link to auto-send live to BBMP")
    else:
        st.success("Road Quality 95%+ - No big potholes!")
else:
    st.info("👆 Upload photo - Location is already captured above for BBMP")
