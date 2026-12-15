import time
import streamlit as st
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from typing import List, Optional
import json

# पेज सेटअप
st.set_page_config(page_title="PlanGrid - UDCPR & Document Verifier", layout="wide")
st.title("🏛️ PlanGrid: Document Verifier & UDCPR / BPMS Assistant")

# साइडबारमध्ये API Key इनपुट
with st.sidebar:
    st.header("⚙️ सेटिंग्ज (Settings)")
    api_key = st.text_input("Gemini API Key टाका:", type="password")
    st.info("सर्व क्षेत्रफळ व FSI आकडेमोड अचूक ३ दशांश स्थळांपर्यंत (0.000) मर्यादित ठेवली आहे.")

# ---------------------------------------------------------
# PYDANTIC SCHEMA (अचूक फॉरमॅटमध्ये डेटा काढण्यासाठी)
# ---------------------------------------------------------
class BoundaryDetails(BaseModel):
    north: str = Field(description="उत्तरेकडील चतुर्सीमा (North boundary)")
    south: str = Field(description="दक्षिणेकडील चतुर्सीमा (South boundary)")
    east: str = Field(description="पूर्वेकडील चतुर्सीमा (East boundary)")
    west: str = Field(description="पश्चिमेकडील चतुर्सीमा (West boundary)")
    road_side: str = Field(description="रोड कोणत्या दिशेला आहे आणि रुंदी किती आहे")
    service_lane: str = Field(description="सर्व्हिस लेन असल्यास कोणत्या दिशेला आहे, नसल्यास 'नाही'")

class DocumentVerificationReport(BaseModel):
    current_owners_7_12: List[str] = Field(
        description="७/१२ उताऱ्यावरील फक्त सध्याचे कायदेशीर मालक. ज्या नावांवर आडवी रेघ (strikethrough), कंस किंवा अंडरलाईन करून नाव कमी/रद्द केले आहे, ती नावे पूर्णपणे वगळावीत."
    )
    purchasers_sale_deed: List[str] = Field(
        description="खरेदीखतातील (Sale Deed) 'लिहून घेणार' (Purchaser / Applicant) यांची अचूक नावे."
    )
    owner_name_mismatch_remarks: str = Field(
        description="७/१२ आणि खरेदीखतातील नावांमध्ये काही फरक (Spelling/Middle name/Surname difference) असल्यास स्पष्ट नमूद करा. पूर्णपणे जुळत असल्यास 'दोन्ही कागदपत्रांमध्ये नावे समान आहेत' असे लिहा."
    )
    survey_number_7_12: str = Field(description="७/१२ नुसार सर्व्हे नंबर / गट नंबर")
    survey_number_sale_deed: str = Field(description="खरेदीखतानुसार सर्व्हे नंबर / गट नंबर")
    survey_mismatch_remarks: str = Field(
        description="सर्व्हे नंबर जुळत असल्यास 'दोन्ही कागदपत्रांमध्ये सर्व्हे नंबर समान आहे' लिहा, अन्यथा As per 7/12 आणि As per Sale Deed मधील फरक स्पष्ट करा."
    )
    plot_number: str = Field(description="प्लॉट नंबर (Plot No.)")
    mouje: str = Field(description="मौजे / गावाचे नाव")
    city_taluka_district: str = Field(description="शहर, तालुका व जिल्हा")
    ward_vibhag_no: str = Field(description="प्रभाग / विभाग क्रमांक किंवा सीटीएस नंबर (असल्यास)")
    plot_dimensions_meters: str = Field(
        description="प्लॉटची लांबी व रुंदी (उदा. 12.000 m x 15.000 m). मूळ कागदपत्रात फूटमध्ये असल्यास १ फूट = 0.3048 मीटर प्रमाणे अचूक ३ दशांश स्थळांपर्यंत रूपांतरित करा."
    )
    plot_area_sq_m: float = Field(
        description="प्लॉटचे एकूण क्षेत्रफळ चौरस मीटरमध्ये (Sq.m) अचूक ३ दशांश स्थळांपर्यंत (उदा. 180.000). जर मूळ क्षेत्रफळ Sq.ft मध्ये असेल तर 0.092903 ने गुणून Sq.m मध्ये द्या."
    )
    area_conversion_note: str = Field(
        description="मूळ कागदपत्रातील क्षेत्रफळ (उदा. Sq.ft किंवा आर) आणि त्याचे Sq.m मधील रूपांतरण तपशील."
    )
    boundaries: BoundaryDetails
    layout_plot_location: str = Field(
        description="अपलोड केलेल्या लेआउट प्लॅन (Layout Copy) मध्ये वरील सर्व्हे नंबर व प्लॉट नंबरनुसार हा प्लॉट नेमका कोठे आहे (उदा. लेआउटच्या ईशान्य कोपऱ्यात, १२ मी. रोडला लागून, प्लॉट क्र. X च्या शेजारी इ.) याचे अचूक वर्णन."
    )

# ---------------------------------------------------------
# TAB 1: DOCUMENT VERIFICATION & LAYOUT EXTRACTOR
# ---------------------------------------------------------
tab1, tab2 = st.tabs(["📄 १. डॉक्युमेंट व्हेरिफिकेशन व चतुर्सीमा", "📐 २. UDCPR नियम व BPMS FSI कॅल्क्युलेटर"])

with tab1:
    st.subheader("७/१२, खरेदीखत (Sale Deed) आणि लेआउट प्लॅन तपासा")
    st.write("PDF किंवा इमेज (JPG/PNG) स्वरूपात कागदपत्रे अपलोड करा. सर्व डेटा एकाच पेजवर व मीटरमध्ये सेट केला जाईल.")

    upload_mode = st.radio("कागदपत्रे कशी जोडायची?", ["📁 फाईल निवडा (PDF / Photo)", "📷 कॅमेऱ्याने थेट फोटो काढा"], horizontal=True)
if upload_mode == "📁 फाईल निवडा (PDF / Photo)":
    upload_mode = st.radio("कागदपत्रे कशी जोडायची?", ["📁 फाईल निवडा (PDF / Photo)", "📷 कॅमेऱ्याने थेट फोटो काढा"], horizontal=True)
    if upload_mode == "📁 फाईल निवडा (PDF / Photo)":
        uploaded_files = st.file_uploader(
            "कागदपत्रे अपलोड करा (७/१२, Sale Deed, Layout Plan इ.)
    else:
        cam_img = st.camera_input("कागदपत्राचा स्पष्ट फोटो काढा (७/१२, खरेदीखत किंवा लेआउट)")
        uploaded_files = [cam_img] if cam_img else []
else:
    cam_img = st.camera_input("कागदपत्राचा स्पष्ट फोटो काढा (७/१२, खरेदीखत किंवा लेआउट)")
    uploaded_files = [cam_img] if cam_img else []",
        type=["pdf", "png", "jpg", "jpeg"],
        accept_multiple_files=True
    )

    if st.button("डेटा काढा आणि व्हेरिफाय करा (Extract & Verify)", type="primary"):
        if not api_key:
            st.error("कृपया डाव्या बाजूला तुमची Gemini API Key टाका.")
        elif not uploaded_files:
            st.warning("कृपया किमान एक डॉक्युमेंट (PDF किंवा Image) अपलोड करा.")
        else:
            with st.spinner("Gemini AI कागदपत्रे वाचून नावे, मोजमापे व लेआउटमधील प्लॉट तपासत आहे..."):
                try:
                    client = genai.Client(api_key=api_key)
                    contents = []
                    for f in uploaded_files:
                        file_bytes = f.read()
                        contents.append(
                            types.Part.from_bytes(data=file_bytes, mime_type=f.type)
                        )

                    prompt = """
                    तुम्ही महाराष्ट्र जमीन महसूल आणि नगररचना (Town Planning / UDCPR) कागदपत्र तपासणी तज्ञ आहात.
                    अपलोड केलेल्या सर्व कागदपत्रांचे (७/१२ उतारा, खरेदीखत / Sale Deed, आणि Layout Plan) बारकाईने विश्लेषण करा:
                    1. ७/१२ उताऱ्यावर ज्या नावांवर रेष मारलेली (strikethrough/crossed out) किंवा अंडरलाईन करून नाव कमी केले आहे, ती जुनी नावे पूर्णपणे वगळा. फक्त सध्याचे कायदेशीर खातेदार (Current Owners) घ्या.
                    2. खरेदीखतातील 'लिहून घेणार' (Purchaser) यांची नावे घ्या आणि ७/१२ शी तपासून काही तफावत असल्यास स्पष्ट लिहा.
                    3. सर्व्हे नंबर / गट नंबर ७/१२ आणि खरेदीखतात समान आहे का ते तपासा. फरक असल्यास 'As per 7/12' आणि 'As per Sale Deed' असे स्पष्ट नमूद करा.
                    4. प्लॉटची लांबी-रुंदी आणि क्षेत्रफळ फूट (Sq.ft) मध्ये असल्यास ते अचूक मीटर (m) आणि चौरस मीटर (Sq.m) मध्ये रूपांतरित करा (सर्व आकडे ३ दशांश स्थळांपर्यंत round करा).
                    5. चतुर्सीमा (उत्तर, दक्षिण, पूर्व, पश्चिम), रोडची बाजू व रुंदी, आणि सर्व्हिस लेन अचूक काढा.
                    6. लेआउट प्लॅन (Layout Map) तपासून त्यातील सर्व्हे नंबर व प्लॉट नंबरनुसार हा प्लॉट लेआउटमध्ये नेमका कुठे आहे ते शोधा.
                    CRITICAL OUTPUT RULE: Even if the uploaded documents (7/12, Sale Deed, Layout) are in Marathi, you MUST transliterate and translate ALL extracted output-including owner names, purchaser names, mouje, taluka, district, boundaries (Chaturseema), layout location, and mismatch remarks-strictly into standard ENGLISH (Latin script) ONLY. Do NOT use Devanagari/Marathi script anywhere in the JSON values.
                    """
                    contents.append(prompt)

                    models_to_try = ['gemini-3.5-flash-lite', 'gemini-2.5-pro', 'gemini-2.0-flash']
                    response = None
                    last_error = None
                    for model_name in models_to_try:
                        for attempt in range(2):
                            try:
                                response = client.models.generate_content(
                                    model=model_name,
                                    contents=contents,
                                    config=types.GenerateContentConfig(
                                        response_mime_type='application/json',
                                        response_schema=DocumentVerificationReport,
                                        temperature=0.1,
                                    ),
                                )
                                break
                            except Exception as err:
                                last_error = err
                                if '503' in str(err) or 'UNAVAILABLE' in str(err):
                                    time.sleep(3)
                                    continue
                                else:
                                    break
                        if response is not None:
                            break
                    if response is None:
                        raise last_error

                    data = json.loads(response.text)

                    # एक-पेज रिपोर्ट डिस्प्ले (Single Page Summary Sheet)
                    st.success("✅ डॉक्युमेंट व्हेरिफिकेशन पूर्ण झाले!")
                    st.markdown("---")
                    st.markdown("### 📋 संकलित प्रॉपर्टी व चतुर्सीमा अहवाल (Single-Page Sheet)")

                    col1, col2 = st.columns(2)
                    with col1:
                        st.markdown("**📍 जमिनीचा तपशील (Location & Survey):**")
                        st.write(f"- **मौजे:** {data['mouje']}")
                        st.write(f"- **शहर / तालुका / जिल्हा:** {data['city_taluka_district']}")
                        st.write(f"- **विभाग / प्रभाग / CTS क्र.:** {data['ward_vibhag_no']}")
                        st.write(f"- **प्लॉट नंबर:** {data['plot_number']}")
                        st.write(f"- **सर्व्हे नंबर (७/१२):** {data['survey_number_7_12']}")
                        st.write(f"- **सर्व्हे नंबर (Sale Deed):** {data['survey_number_sale_deed']}")
                        if "समान" not in data['survey_mismatch_remarks']:
                            st.warning(f"⚠️ **सर्व्हे नंबर तफावत:** {data['survey_mismatch_remarks']}")
                        else:
                            st.info(f"✔️ {data['survey_mismatch_remarks']}")

                    with col2:
                        st.markdown("**📏 प्लॉट मोजमाप (Metric Conversion - 3 Decimals):**")
                        st.write(f"- **प्लॉट साईज (Dimensions):** {data['plot_dimensions_meters']}")
                        st.write(f"- **एकूण प्लॉट क्षेत्रफळ:** `{data['plot_area_sq_m']:.3f} Sq.m`")
                        st.caption(f"नोंद: {data['area_conversion_note']}")

                        st.markdown("**🗺️ लेआउट प्लॅनमधील स्थान (Layout Location):**")
                        st.info(data['layout_plot_location'])

                    st.markdown("---")
                    col3, col4 = st.columns(2)
                    with col3:
                        st.markdown("**👤 मालकी हक्क तपासणी (Ownership Check):**")
                        st.write("**सध्याचे ७/१२ खातेदार (कमी केलेली नावे वगळून):**")
                        for owner in data['current_owners_7_12']:
                            st.write(f"  - {owner}")
                        st.write("**खरेदीखतानुसार लिहून घेणार (Applicant):**")
                        for buyer in data['purchasers_sale_deed']:
                            st.write(f"  - {buyer}")
                        if "समान" not in data['owner_name_mismatch_remarks']:
                            st.warning(f"⚠️ **नावातील तफावत:** {data['owner_name_mismatch_remarks']}")
                        else:
                            st.info(f"✔️ {data['owner_name_mismatch_remarks']}")

                    with col4:
                        st.markdown("**🧭 चतुर्सीमा (Boundaries):**")
                        b = data['boundaries']
                        st.table({
                            "दिशा (Direction)": ["उत्तर (North)", "दक्षिण (South)", "पूर्व (East)", "पश्चिम (West)", "रोड बाजू", "सर्व्हिस लेन"],
                            "तपशील (Details)": [b['north'], b['south'], b['east'], b['west'], b['road_side'], b['service_lane']]
                        })

                except Exception as e:
                    st.error(f"त्रुटी आली आहे: {e}")

# ---------------------------------------------------------
# TAB 2: UDCPR RULES & BPMS FSI CALCULATOR
# ---------------------------------------------------------
with tab2:
    st.subheader("UDCPR नियमावली व BPMS FSI इनपुट कॅल्क्युलेटर (Non-Congested Area)")
    st.caption("सर्व गणना अचूक ३ दशांश स्थळांपर्यंत (0.000) केली जाते.")

    c1, c2, c3 = st.columns(3)
    with c1:
        authority_type = st.selectbox(
            "प्राधिकरण प्रकार (Authority):",
            ["Municipal Corporation (उदा. अमरावती म.न.पा.)", "Municipal Council / Nagar Panchayat (नगर परिषद)"]
        )
        road_width = st.number_input("रस्त्याची रुंदी (Road Width in meters):", min_value=3.0, max_value=60.0, value=12.0, step=0.5, format="%.3f")
        building_height = st.number_input("इमारतीची प्रस्तावित उंची (Building Height in meters):", min_value=3.0, max_value=100.0, value=10.5, step=0.5, format="%.3f")

    with c2:
        net_plot_area = st.number_input("निव्वळ प्लॉट क्षेत्रफळ (Net Plot Area in Sq.m):", min_value=10.0, value=200.000, step=1.0, format="%.3f")
        proposed_res_bua = st.number_input("प्रस्तावित Residential Built-up Area (Sq.m):", min_value=0.0, value=180.000, step=1.0, format="%.3f")
        proposed_comm_bua = st.number_input("प्रस्तावित Commercial Built-up Area (Sq.m):", min_value=0.0, value=60.000, step=1.0, format="%.3f")

    with c3:
        plot_width_front = st.number_input("प्लॉटची रुंदी / Frontage (meters):", min_value=2.0, value=12.000, step=0.5, format="%.3f")
        is_row_housing = st.checkbox("लहान प्लॉट / Row Housing (< 150 Sq.m व उंची <= 10m)")

    st.markdown("---")

    # 1. UDCPR मार्जिन व प्रोजेक्शन नियम (Table 6-D & Reg 6.2.3 नुसार)
    # फ्रंट मार्जिन (Non-congested residential/mixed सामान्य दर)
    if road_width < 9.0:
        front_margin = 3.000
    elif 9.0 <= road_width < 12.0:
        front_margin = 3.000
    elif 12.0 <= road_width < 18.0:
        front_margin = 3.000 if building_height <= 15.0 else 4.500
    elif 18.0 <= road_width < 24.0:
        front_margin = 4.500
    elif 24.0 <= road_width < 30.0:
        front_margin = 4.500 if building_height <= 15.0 else 6.000
    else:
        front_margin = 6.000

    # बाजूचे व मागील मार्जिन (Side & Rear Margin & H/5 नियम)
    if building_height <= 10.0 and is_row_housing:
        side_margin = 0.000
        rear_margin = 1.500
        h_by_5_note = "लागू नाही (उंची <= 10m)"
    elif building_height <= 15.0:
        side_margin = 1.500 if road_width < 12.0 else 2.000
        rear_margin = 1.500 if road_width < 12.0 else 2.000
        h_by_5_note = "लागू नाही (उंची <= 15m साठी किमान 1.5m/2.0m)"
    else:
        h_by_5 = round(building_height / 5.0, 3)
        min_req = 3.000 if building_height <= 24.0 else 6.000
        side_margin = max(h_by_5, min_req)
        rear_margin = max(h_by_5, min_req)
        h_by_5_note = f"लागू आहे: H/5 = {h_by_5:.3f} m (कमाल मर्यादा 12.000 m; उंची > 24m असल्यास किमान 6.000 m फायर मार्जिन)"

    # आर्किटेक्चरल प्रोजेक्शन व बाल्कनी (Reg 6.2.6 / 6.6 नुसार)
    weather_shade_proj = round(min(0.750, side_margin * 0.5), 3) if side_margin > 0 else 0.000
    balcony_max_width = round(min(1.500, front_margin * 0.5), 3)

    # 2. UDCPR FSI (Table 6-G) व BPMS Ancillary (60% Res / 80% Comm) गणना
    basic_fsi = 1.100 if "Municipal Corporation" in authority_type else 1.000

    # रोड रुंदीनुसार कमाल Premium + TDR मर्यादा (Table 6-G Non-Congested)
    if road_width < 9.0:
        max_prem_fsi, max_tdr_fsi = 0.000, 0.000
    elif 9.0 <= road_width < 12.0:
        max_prem_fsi, max_tdr_fsi = 0.300, 0.400
    elif 12.0 <= road_width < 18.0:
        max_prem_fsi, max_tdr_fsi = 0.500, 0.650
    elif 18.0 <= road_width < 24.0:
        max_prem_fsi, max_tdr_fsi = 0.500, 0.900
    elif 24.0 <= road_width < 30.0:
        max_prem_fsi, max_tdr_fsi = 0.500, 1.150
    else:
        max_prem_fsi, max_tdr_fsi = 0.500, 1.400

    max_base_potential_fsi = round(basic_fsi + max_prem_fsi + max_tdr_fsi, 3)

    # प्रस्तावित एकूण BUA आणि आवश्यक Base vs Ancillary विभागणी
    total_proposed_bua = round(proposed_res_bua + proposed_comm_bua, 3)
    basic_permissible_bua = round(net_plot_area * basic_fsi, 3)

    # तुमच्या BPMS लॉजिकनुसार:
    # जर एकूण प्रस्तावित BUA हा Basic FSI पेक्षा जास्त असेल, तर Res वर 60% व Comm वर 80% प्रमाणे Ancillary विभाजन
    # प्रत्येक घटकाचा Base FSI = BUA / (1 + Ancillary%)
    req_res_base_bua = round(proposed_res_bua / 1.60, 3)
    req_res_ancillary_bua = round(proposed_res_bua - req_res_base_bua, 3)

    req_comm_base_bua = round(proposed_comm_bua / 1.80, 3)
    req_comm_ancillary_bua = round(proposed_comm_bua - req_comm_base_bua, 3)

    total_req_base_bua = round(req_res_base_bua + req_comm_base_bua, 3)
    total_req_ancillary_bua = round(req_res_ancillary_bua + req_comm_ancillary_bua, 3)

    # जर एकूण Base BUA Basic FSI पेक्षा कमी किंवा समान असेल तर Ancillary शून्य ठेवता येते
    if total_proposed_bua <= basic_permissible_bua:
        bpms_basic_used_bua = total_proposed_bua
        bpms_prem_tdr_needed_bua = 0.000
        bpms_ancillary_needed_bua = 0.000
        bpms_res_ancillary_bua = 0.000
        bpms_comm_ancillary_bua = 0.000
        bpms_note = "एकूण बांधकाम Basic FSI च्या आत असल्यामुळे प्रीमियम, TDR किंवा Ancillary FSI ची आवश्यकता नाही."
    else:
        # Basic FSI पूर्ण वापरून उरलेला Base BUA Premium/TDR मधून व त्यावर प्रमाणशीर Ancillary
        bpms_basic_used_bua = basic_permissible_bua
        bpms_prem_tdr_needed_bua = round(max(0.000, total_req_base_bua - basic_permissible_bua), 3)
        bpms_res_ancillary_bua = req_res_ancillary_bua
        bpms_comm_ancillary_bua = req_comm_ancillary_bua
        bpms_ancillary_needed_bua = total_req_ancillary_bua
        bpms_note = "प्रस्तावित क्षेत्र Basic FSI पेक्षा जास्त असल्याने Res वर 60% व Comm वर 80% Ancillary FSI आणि आवश्यक Premium/TDR मोजला आहे."

    # FSI गुणोत्तरे (3 Decimals)
    consumed_basic_fsi = round(bpms_basic_used_bua / net_plot_area, 3)
    consumed_prem_tdr_fsi = round(bpms_prem_tdr_needed_bua / net_plot_area, 3)
    consumed_ancillary_fsi = round(bpms_ancillary_needed_bua / net_plot_area, 3)
    final_total_fsi = round(total_proposed_bua / net_plot_area, 3)

    # आउटपुट मांडणी
    r1, r2 = st.columns(2)
    with r1:
        st.markdown("### 🚧 मार्जिन आणि प्रोजेक्शन नियम (UDCPR)")
        st.table({
            "नियम घटक": [
                "किमान फ्रंट मार्जिन (Front Setback)",
                "बाजूचे मार्जिन (Side Margin)",
                "मागील मार्जिन (Rear Margin)",
                "H/5 नियम स्थिती",
                "Weather Shade / Chajja प्रोजेक्शन",
                "कमाल बाल्कनी रुंदी (Balcony Width)"
            ],
            "मोजमाप (Meters)": [
                f"{front_margin:.3f} m",
                f"{side_margin:.3f} m",
                f"{rear_margin:.3f} m",
                h_by_5_note,
                f"{weather_shade_proj:.3f} m (मार्जिनमध्ये जास्तीत जास्त 0.750 m)",
                f"{balcony_max_width:.3f} m (किंवा मंजूर FSI मध्ये Enclosed Balcony)"
            ]
        })

    with r2:
        st.markdown("### 📊 BPMS FSI इनपुट व्हॅल्यूज (3 Decimals)")
        st.info(bpms_note)
        st.table({
            "BPMS इनपुट पॅरामीटर": [
                "१. Net Plot Area",
                "२. Permissible Basic FSI (दर / क्षेत्र)",
                "३. Max Permissible Premium + TDR FSI (रोडनुसार)",
                "४. प्रस्तावित एकूण BUA (Res + Comm)",
                "५. BPMS Basic FSI Input",
                "६. BPMS Premium + TDR Input",
                "७. Residential Ancillary (60% प्रमाणे)",
                "८. Commercial Ancillary (80% प्रमाणे)",
                "९. एकूण BPMS Ancillary Input (Res + Comm)",
                "१०. अंतिम एकूण FSI (Final Consumed FSI)"
            ],
            "व्हॅल्यू (Sq.m / FSI)": [
                f"{net_plot_area:.3f} Sq.m",
                f"{basic_fsi:.3f} ({basic_permissible_bua:.3f} Sq.m)",
                f"Prem: {max_prem_fsi:.3f} + TDR: {max_tdr_fsi:.3f} (एकूण Base कमाल: {max_base_potential_fsi:.3f})",
                f"{total_proposed_bua:.3f} Sq.m (Res: {proposed_res_bua:.3f} + Comm: {proposed_comm_bua:.3f})",
                f"{consumed_basic_fsi:.3f} FSI ({bpms_basic_used_bua:.3f} Sq.m)",
                f"{consumed_prem_tdr_fsi:.3f} FSI ({bpms_prem_tdr_needed_bua:.3f} Sq.m)",
                f"{bpms_res_ancillary_bua:.3f} Sq.m",
                f"{bpms_comm_ancillary_bua:.3f} Sq.m",
                f"{consumed_ancillary_fsi:.3f} FSI ({bpms_ancillary_needed_bua:.3f} Sq.m)",
                f"{final_total_fsi:.3f} FSI ({total_proposed_bua:.3f} Sq.m)"
            ]
        })

        if (consumed_basic_fsi + consumed_prem_tdr_fsi) > max_base_potential_fsi:
            st.error(
                f"⚠️ चेतावणी: तुमचा आवश्यक Base FSI ({consumed_basic_fsi + consumed_prem_tdr_fsi:.3f}) हा "
                f"{road_width:.3f}m रोडसाठी अनुज्ञेय कमाल Base FSI ({max_base_potential_fsi:.3f}) पेक्षा जास्त आहे!"
            )
