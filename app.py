import streamlit as st
import cv2
import numpy as np
from PIL import Image
import pandas as pd
from datetime import datetime
import urllib.parse

st.set_page_config(page_title="Pothole Detection - Smart City")
st.title("🕳️ Smart Pothole Detection")
st.write("Upload road photo -> Get Length, Depth, Danger & Auto Report to Municipality")

# --- User Inputs ---
col1, col2 = st.columns(2)
with col1:
    location = st.text_input("📍 Road Location / Area", placeholder="e.g. MG Road, Bengaluru")
    road_type = st.selectbox("Road Type", ["Main Road", "Residential Street", "Highway", "Village Road"])
with col2:
    # Assume photo covers approx 3 meters wide road - for estimation
    road_width_m = st.number_input("Approx Road Width in Photo (meters)", value=3.0)
    reporter = st.text_input("Your Name", placeholder="e.g. Poorvi")

uploaded = st.file_uploader("Upload Road Image", type=["jpg", "png", "jpeg"])

if uploaded is not None:
    image = Image.open(uploaded)
    st.image(image, caption="Uploaded Image", use_container_width=True)
    img = np.array(image.convert("RGB"))
    h_img, w_img, _ = img.shape
    
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    result = img.copy()
    data = []
    
    # Pixels to cm: road width in meters covers image width
    px_to_cm = (road_width_m * 100) / w_img

    for i, c in enumerate(contours):
        area_px = cv2.contourArea(c)
        if area_px > 500:
            x, y, w, h = cv2.boundingRect(c)
            # Length & Width in cm
            length_cm = round(w * px_to_cm, 1)
            width_cm = round(h * px_to_cm, 1)
            area_cm2 = round(area_px * (px_to_cm ** 2), 1)
            
            # Depth Estimation: darker inside = deeper
            roi = gray[y:y+h, x:x+w]
            darkness = 255 - np.mean(roi) if roi.size > 0 else 0
            # Map darkness 0-150 to depth 0-15 cm
            depth_cm = round(min(15, max(1, darkness / 10)), 1)
            
            # Danger % : based on area + depth
            danger = min(100, int((area_cm2 / 5000 * 50) + (depth_cm / 15 * 50)))
            
            if danger >= 70:
                level, color = "🔴 HIGH DANGER", (255, 0, 0)
            elif danger >= 40:
                level, color = "🟡 MEDIUM", (255, 165, 0)
            else:
                level, color = "🟢 LOW", (0, 200, 0)
            
            cv2.rectangle(result, (x, y), (x+w, y+h), color, 3)
            cv2.putText(result, f"{danger}%", (x, y-5), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
            
            data.append({
                "Pothole #": i+1,
                "Length (cm)": length_cm,
                "Width (cm)": width_cm,
                "Depth Est. (cm)": depth_cm,
                "Area (cm2)": area_cm2,
                "Danger %": danger,
                "Level": level
            })

    st.image(result, caption="Detection Result", use_container_width=True)

    if data:
        df = pd.DataFrame(data)
        st.subheader("📊 Detailed Report")
        st.dataframe(df, use_container_width=True)

        # Road Quality Score
        avg_danger = df["Danger %"].mean()
        road_quality = max(0, int(100 - avg_danger))
        if road_quality > 70:
            q_label = "✅ GOOD ROAD"
        elif road_quality > 40:
            q_label = "⚠️ NEEDS REPAIR"
        else:
            q_label = "🚨 VERY BAD - URGENT REPAIR"
        
        st.metric("Road Quality Score", f"{road_quality} / 100", q_label)
        st.progress(road_quality / 100)
        st.write(f"**Total Potholes:** {len(df)} | **Avg Depth:** {df['Depth Est. (cm)'].mean():.1f} cm | **Max Danger:** {df['Danger %'].max()}%")

        # --- Auto Municipality Report ---
        st.subheader("🏛️ Send to Municipality")
        st.write("This will create a ready report for BBMP / Municipality")
        
        report_text = f"""POTHOLE REPORT - {datetime.now().strftime('%d %b %Y, %I:%M %p')}
Location: {location if location else 'Not Given'}
Road Type: {road_type}
Reporter: {reporter if reporter else 'Citizen'}
Total Potholes: {len(df)}
Road Quality: {road_quality}/100 - {q_label}
Avg Depth: {df['Depth Est. (cm)'].mean():.1f} cm
Max Danger: {df['Danger %'].max()}%
Details: {df.to_dict('records')}
Please repair urgently.
"""
        st.text_area("Auto-Generated Report", report_text, height=180)
        
        # Download CSV
        csv = df.to_csv(index=False).encode('utf-8')
        st.download_button("📥 Download Report CSV", csv, "pothole_report.csv", "text/csv")
        
        # Send via Email (opens Gmail)
        email_body = urllib.parse.quote(report_text)
        email_link = f"mailto:bbmp@example.com?subject=Pothole Report - {urllib.parse.quote(location)}&body={email_body}"
        st.link_button("📧 Send Report to Municipality via Email", email_link)
        
        # Send via WhatsApp
        wa_text = urllib.parse.quote(report_text)
        st.link_button("💬 Send Report via WhatsApp", f"https://wa.me/?text={wa_text}")
        
        st.success("✅ Report ready! Click Email / WhatsApp above to auto-send to Municipality. For full automatic sending, we need to connect Gmail API / BBMP portal - tell me and I will add that next.")
    else:
        st.info("No big potholes found - Road looks good!")
else:
    st.info("👆 Upload a photo to start")
