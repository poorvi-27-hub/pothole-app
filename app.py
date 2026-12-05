import streamlit as st
import cv2
import numpy as np
from PIL import Image

st.set_page_config(page_title="Pothole Detection")
st.title("🕳️ Pothole Detection App")
st.write("Upload a road photo and I will find potholes!")

uploaded = st.file_uploader("Choose a road image", type=["jpg", "png", "jpeg"])

if uploaded is not None:
    image = Image.open(uploaded)
    st.image(image, caption="Uploaded Image", use_container_width=True)
    
    # Convert to OpenCV
    img = np.array(image.convert("RGB"))
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 50, 150)
    
    # Find contours = possible potholes
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    result = img.copy()
    count = 0
    for c in contours:
        area = cv2.contourArea(c)
        if area > 500:
            x, y, w, h = cv2.boundingRect(c)
            cv2.rectangle(result, (x, y), (x+w, y+h), (255, 0, 0), 3)
            count += 1
    
    st.image(result, caption=f"Detected {count} possible potholes!", use_container_width=True)
    st.success(f"Done! Found {count} pothole-like areas.")
else:
    st.info("👆 Please upload an image to start")
