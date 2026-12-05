import streamlit as st
import cv2
import numpy as np
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS
import pandas as pd
from datetime import datetime
import requests

st.set_page_config(page_title="Auto Pothole Detection")
st.title("🕳️ Auto Pothole Detection")
st.write("Just upload a photo. Rest is automatic.")

# --- SETTING: Auto-Send ON by default ---
auto_send = st.toggle("✅ Auto-Send to Municipality", value=True, help="If ON, report goes automatically after detection. No button needed.")
# Paste your Google Sheet link here for real auto-send
MUNICIPALITY_WEBHOOK = ""  # e.g. https://script.google.com/macros/s/XXXX/exec

def get_gps(image):
    try:
        exif = image._getexif()
        if not exif: return None, None
        gps_info = {}
        for tag, val in exif.items():
            if TAGS.get(tag, tag) == "GPSInfo":
                for t in val: gps_info[GPSTAGS.get(t, t)] = val[t]
        if "GPSLatitude" in gps_info:
            lat = gps_info["GPSLatitude"][0] + gps_info["GPSLatitude"][1]/60 + gps_info["GPSLatitude"][2]/3600
            if gps_info.get("GPSLatitudeRef") == "S": lat = -lat
            lon = gps_info["GPSLongitude"][0] + gps_info["GPSLongitude"][1]/60 + gps_info["GPSLongitude"][2]/3600
            if gps_info.get("GPSLongitudeRef") == "W": lon = -lon
            return lat, lon
    except: pass
    return None, None

# --- NO INPUTS - ONLY PHOTO ---
uploaded = st.file_uploader("Upload Road Photo", type=["jpg","png","jpeg"])
camera = st.camera_input("Or Take Photo Now")
source = camera if camera is not None else uploaded

if source is not None:
    image = Image.open(source)
    st.image(image, caption="Your Photo", use_container_width=True)

    # 1. AUTO LOCATION
    lat, lon = get_gps(image)
    if lat:
        st.success(f"📍 Auto Location: {lat:.5f}, {lon:.5f}")
        st.map(pd.DataFrame([{"lat": lat, "lon": lon}]))
        location_text = f"https://maps.google.com/?q={lat},{lon}"
    else:
        lat, lon = 12.9716, 77.5946
        location_text = "GPS not in photo - Turn ON Location in Camera"
        st.warning("⚠️ No GPS in this photo. Turn ON Location for exact location next time.")

    # 2. AUTO MEASUREMENT - Lane = 3.5m reference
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
            cv2.putText(result, f"{danger}%", (x, y-5), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
            rows.append({"Pothole": i+1, "Length (cm)": length, "Width (cm)": width, "Depth Est. (cm)": depth, "Danger %": danger})

    st.image(result, caption="Auto Detection", use_container_width=True)

    if rows:
        df = pd.DataFrame(rows)
        road_quality = max(0, int(100 - (df["Length (cm)"].sum()*df["Width (cm)"].sum()/(350*200)*100) - df["Danger %"].mean()*0.3))
        st.subheader("📊 Automatic Results")
        st.dataframe(df, use_container_width=True)
        st.metric("Road Quality", f"{road_quality}%")
        st.progress(road_quality/100)
        st.metric("Avg Depth (Est.)", f"{df['Depth Est. (cm)'].mean():.1f} cm")
        st.metric("Max Danger", f"{df['Danger %'].max()}%")

        # 3. AUTOMATIC SEND - NO BUTTON
        payload = {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "location": location_text, "lat": lat, "lon": lon, "total": len(df), "road_quality": road_quality, "avg_depth": round(float(df['Depth Est. (cm)'].mean()),1), "max_danger": int(df['Danger %'].max()), "details": str(rows)}
        
        if auto_send:
            if MUNICIPALITY_WEBHOOK:
                try:
                    r = requests.post(MUNICIPALITY_WEBHOOK, json=payload, timeout=10)
                    if r.status_code == 200:
                        st.success("🏛️ ✅ AUTOMATICALLY SENT to Municipality! No button pressed.")
                    else:
                        st.warning("Auto-send failed, saving locally...")
                except:
                    st.warning("No internet to Municipality, report saved below")
            else:
                st.success("🏛️ ✅ Ready to Auto-Send! (Add your Sheet link to make it go live)")
                st.info("Demo Mode: Report is auto-generated. Add webhook link to send live.")
            # Always give download as backup
            st.download_button("📥 Download Report", df.to_csv(index=False), "report.csv")
        else:
            st.info("Auto-Send is OFF. Turn it ON at top to send automatically.")
            st.download_button("📥 Download Report", df.to_csv(index=False), "report.csv")
    else:
        st.success("Road Quality: 95%+ - No big potholes!")
else:
    st.info("👆 Upload a photo - Length, Depth, Location, Road Quality & Municipality Send are ALL automatic")
