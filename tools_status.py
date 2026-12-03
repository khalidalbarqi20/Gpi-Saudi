# -*- coding: utf-8 -*-
"""
فحص الأدوات الخارجية + التحقق من المعالم السياحية - Gpi-Saudi

1) check_tools(): فحص حيّ خفيف لـ Mapbox و Google Places (قريب + بحث نصي).
   - يطلب أقل حقول ممكنة (معرّف فقط) فيكون أرخص مستوى فوترة عند Google.
   - لا يظهر المفتاح أبداً في أي رسالة.
2) with_run_stats(): يضيف نتيجة التحليل الحالي (كم محل جلبت كل أداة).
3) verify_tourist_places(): يحذف من "المعالم السياحية" ما ليس سياحياً (مساجد...)
   وما ليس عليه زيارات فعلية حسب مراجعات Google.
"""
import re
import time
import requests

try:  # تخزين مؤقت 15 دقيقة داخل Streamlit، وبدونه تبقى الدالة تعمل عادي
    import streamlit as _st
    _cache = _st.cache_data(ttl=900, show_spinner=False)
except Exception:  # pragma: no cover
    def _cache(f):
        f.clear = lambda: None
        return f

TIMEOUT = 6

# ── إعدادات التحقق من المعالم (قابلة للتعديل) ──
MIN_REVIEWS = 15        # أقل عدد مراجعات Google ليُعتبر المعلم "يزوره الناس"
STRONG_REVIEWS = 100    # استثناء المعلم الديني التاريخي: لازم مراجعات كثيرة
_RELIGIOUS_TYPES = {"mosque", "place_of_worship", "church", "hindu_temple",
                    "synagogue", "cemetery", "funeral_home"}
_HISTORIC_TYPES = {"historical_landmark", "cultural_landmark", "monument",
                   "museum", "historical_place"}
_RELIGIOUS_NAME = re.compile(r"(مسجد|جامع|مصلى|مصلّى|مقبرة|mosque|masjid|musalla|cemetery)", re.I)


def _scrub(text, *secrets):
    text = str(text or "")
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text[:200]


def _res(id_, name, icon, state, detail, hint="", ms=None):
    return {"id": id_, "name": name, "icon": icon, "state": state,
            "detail": detail, "hint": hint, "ms": ms, "run": ""}


# ═════════════════════════ Mapbox ═════════════════════════
def check_mapbox(token):
    nm, ic = "Mapbox", "🟦"
    if not token:
        return _res("mapbox", nm, ic, "off", "المفتاح غير مضاف", "أضف MAPBOX_TOKEN في secrets")
    t0 = time.time()
    try:
        r = requests.get(
            "https://api.mapbox.com/search/searchbox/v1/category/cafe",
            params={"access_token": token, "proximity": "46.6753,24.7136", "limit": 1, "language": "ar"},
            timeout=TIMEOUT)
    except requests.exceptions.Timeout:
        return _res("mapbox", nm, ic, "fail", "انتهت مهلة الاتصال", "جرّب إعادة الفحص بعد قليل")
    except requests.exceptions.RequestException:
        return _res("mapbox", nm, ic, "fail", "تعذّر الاتصال بالخدمة", "تحقق من الشبكة")
    ms = int((time.time() - t0) * 1000)
    c = r.status_code
    if c == 200:
        return _res("mapbox", nm, ic, "ok", "يعمل - استجاب بنجاح", ms=ms)
    if c == 401:
        return _res("mapbox", nm, ic, "fail", "التوكن غير صالح (401)", "تأكد أن MAPBOX_TOKEN منسوخ كاملاً ويبدأ بـ pk.", ms)
    if c == 403:
        return _res("mapbox", nm, ic, "fail", "التوكن ممنوع (403)", "أزل قيود الروابط (URL restrictions) عن التوكن", ms)
    if c == 429:
        return _res("mapbox", nm, ic, "limited", "تجاوز حد الطلبات (429)", "انتظر أو ارفع الحصة", ms)
    return _res("mapbox", nm, ic, "fail", f"رد غير متوقع ({c})", "", ms)


# ═════════════════════════ Google ═════════════════════════
def google_reason(code, status, msg):
    """يحوّل رد خطأ Google إلى (حالة، سبب عربي، تلميح). يُستخدم بالفحص الحي وبأخطاء التحليل الفعلي."""
    status, low = str(status or ""), str(msg or "").lower()
    if status == "API_KEY_INVALID" or "api key not valid" in low:
        return "fail", "المفتاح غير صالح", "تأكد من GOOGLE_PLACES_API_KEY في secrets"
    if "billing" in low:
        return "fail", "الفوترة غير مفعّلة", "فعّل الفوترة على مشروع Google Cloud"
    if status == "SERVICE_DISABLED" or "has not been used" in low or "is disabled" in low:
        return "fail", "Places API (New) غير مفعّلة", "فعّلها من Google Cloud ← APIs & Services"
    if "referer" in low or "ip address" in low or "not authorized" in low or "restriction" in low:
        return ("fail", "قيود المفتاح تمنع السيرفر",
                "اجعل Application restriction = None وقيّده بـ Places API فقط")
    if code == 429 or status == "RESOURCE_EXHAUSTED":
        return "limited", "تجاوز الحصة (429)", "راجع حدود الاستخدام في Google Cloud"
    if code == 0 or status == "NETWORK":
        return "fail", "تعذّر الاتصال بالخدمة", "تحقق من الشبكة"
    if code in (401, 403) or status == "PERMISSION_DENIED":
        return "fail", f"ممنوع ({code})", "راجع صلاحيات المفتاح"
    return "fail", f"رد غير متوقع ({code})", _scrub(msg)[:80]


def _google_error(r, key, id_, nm, ic, ms):
    try:
        e = (r.json() or {}).get("error", {}) or {}
    except Exception:
        e = {}
    st_, detail, hint = google_reason(r.status_code, e.get("status", ""), _scrub(e.get("message", ""), key))
    return _res(id_, nm, ic, st_, detail, hint, ms)


def _google_call(key, endpoint, body, id_, nm, ic):
    if not key:
        return _res(id_, nm, ic, "off", "المفتاح غير مضاف", "أضف GOOGLE_PLACES_API_KEY في secrets")
    t0 = time.time()
    try:
        r = requests.post(
            f"https://places.googleapis.com/v1/{endpoint}", json=body, timeout=TIMEOUT,
            headers={"Content-Type": "application/json", "X-Goog-Api-Key": key,
                     "X-Goog-FieldMask": "places.id"})
    except requests.exceptions.Timeout:
        return _res(id_, nm, ic, "fail", "انتهت مهلة الاتصال", "جرّب إعادة الفحص بعد قليل")
    except requests.exceptions.RequestException:
        return _res(id_, nm, ic, "fail", "تعذّر الاتصال بالخدمة", "تحقق من الشبكة")
    ms = int((time.time() - t0) * 1000)
    if r.status_code == 200:
        return _res(id_, nm, ic, "ok", "يعمل - استجاب بنجاح", ms=ms)
    return _google_error(r, key, id_, nm, ic, ms)


def check_google_nearby(key):
    body = {"includedTypes": ["cafe"], "maxResultCount": 1, "languageCode": "ar",
            "locationRestriction": {"circle": {"center": {"latitude": 24.7136, "longitude": 46.6753},
                                               "radius": 1000.0}}}
    return _google_call(key, "places:searchNearby", body, "google_nearby", "Google Places (قريب)", "🟢")


def check_google_search(key):
    body = {"textQuery": "معالم سياحية الرياض", "languageCode": "ar", "maxResultCount": 1}
    return _google_call(key, "places:searchText", body, "google_search", "بحث Google (نصي)", "🔎")


@_cache
def check_tools(mapbox_token, google_key):
    """يرجع قائمة حالات الأدوات الثلاث (مخزّنة 15 دقيقة)."""
    return [check_mapbox(mapbox_token), check_google_nearby(google_key), check_google_search(google_key)]


def with_run_stats(tools, source_stats):
    """يضيف نتيجة التحليل الحالي لكل أداة (كم محل جلبت فعلياً)."""
    out = []
    ss = source_stats or {}
    for t in tools or []:
        t = dict(t)
        if ss:
            if t["id"] == "mapbox" and "mapbox_total" in ss:
                n = int(ss.get("mapbox_total") or 0)
                t["run"] = f"جلبت {n} محل في هذا التحليل"
                if t["state"] == "ok" and n == 0:
                    t["state"] = "limited"
                    t["detail"] = "تعمل لكن لم تجلب نتائج هنا"
                    t["hint"] = "طبيعي في المناطق قليلة المحلات"
            elif t["id"] == "google_nearby" and "google_places_total" in ss:
                used = "google_places" in (ss.get("sources_used") or [])
                n = int(ss.get("google_places_total") or 0)
                ge = ss.get("google_errors") or {}
                if used and ge.get("failed"):
                    # الفحص الحي (أصغر طلب) نجح لكن طلبات التحليل الفعلية فشلت: نعرض السبب الحقيقي
                    sample = ge.get("sample") or {}
                    stt, detail, hint = google_reason(sample.get("code"), sample.get("status"), sample.get("msg"))
                    t["state"] = stt
                    t["detail"] = f"فشل {ge['failed']} من {ge.get('total', '?')} طلب في التحليل: {detail}"
                    t["hint"] = hint
                    t["run"] = f"جلبت {n} محل في هذا التحليل"
                elif used:
                    t["run"] = f"جلبت {n} محل في هذا التحليل"
                    if t["state"] == "ok" and n == 0:
                        t["state"] = "limited"
                        t["detail"] = "تعمل لكن لم تجلب نتائج هنا"
                        t["hint"] = "طبيعي في المناطق قليلة المحلات"
            elif t["id"] == "google_search" and "tourism_checked" in ss:
                t["run"] = (f"فُحص {int(ss.get('tourism_checked') or 0)} معلم"
                            f" • حُذف {int(ss.get('tourism_removed') or 0)} غير سياحي/قليل الزيارة")
        out.append(t)
    return out


# ═════════════════ التحقق من المعالم السياحية ═════════════════
def verify_tourist_places(places, min_reviews=MIN_REVIEWS, strong_reviews=STRONG_REVIEWS):
    """
    يرجع (kept, removed). كل عنصر في removed: {'name','reason'}.
    - يحذف المساجد/أماكن العبادة (إلا المعلم التاريخي بمراجعات كثيرة).
    - المعلم الذي مصدره Google لازم تكون مراجعاته >= min_reviews.
    - من لا يملك بيانات Google يبقى لكن tourism_verified=False.
    """
    kept, removed = [], []
    for p in places or []:
        name = p.get("name") or ""
        types = set(p.get("types") or [])
        srcs = p.get("sources") or [p.get("source")]
        has_g = "google_places" in srcs
        try:
            reviews = int(p.get("reviews") or 0)
        except (TypeError, ValueError):
            reviews = 0
        religious = bool(types & _RELIGIOUS_TYPES) or bool(_RELIGIOUS_NAME.search(name))
        historic = bool(types & _HISTORIC_TYPES)
        if religious and not (historic and reviews >= strong_reviews):
            removed.append({"name": name, "reason": "مكان ديني وليس معلماً سياحياً"})
        elif has_g and reviews < min_reviews:
            removed.append({"name": name, "reason": f"زيارات قليلة ({reviews} مراجعة)"})
        else:
            q = dict(p)
            q["tourism_verified"] = bool(has_g)
            kept.append(q)
    return kept, removed
