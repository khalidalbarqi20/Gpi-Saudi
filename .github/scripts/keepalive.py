import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

URL = "https://khalidalbarqi20-gpi-saudi-app-bskjgn.streamlit.app"

opts = Options()
for a in ["--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--window-size=1280,900"]:
    opts.add_argument(a)

driver = webdriver.Chrome(options=opts)
try:
    driver.get(URL)
    time.sleep(15)
    btns = driver.find_elements(By.XPATH, "//button[contains(., 'get this app back up')]")
    if btns:
        btns[0].click()
        print("wake button clicked")
        time.sleep(60)
    else:
        print("app already awake")
    time.sleep(10)
finally:
    driver.quit()
