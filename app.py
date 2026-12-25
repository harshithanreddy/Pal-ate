"""Run with:  streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="Palworld Voice-of-Player", page_icon="🐾", layout="wide")

from pwvop import dashboard  # noqa: E402

dashboard.render()