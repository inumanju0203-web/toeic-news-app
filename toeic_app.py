import os
import re
import sqlite3
from collections import Counter
from datetime import datetime, timedelta

from bs4 import BeautifulSoup
import feedparser
from google import genai
import gspread
import requests
import streamlit as st

# ==========================================
# 基本設定
# ==========================================
DB_PATH = "toeic_epop.db"  # ローカル辞書（dictionaryテーブル）読み取り用

st.set_page_config(page_title="TOEIC新聞記事対策", page_icon="📘", layout="centered")

if "today_done" not in st.session_state:
    st.session_state.today_done = 0

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Zen+Maru+Gothic:wght@500;700&display=swap');

.stApp, h1, h2, h3, h4, h5, h6, p, label, input, button,
[data-testid="stMarkdownContainer"] p,
[data-testid="stTab"] div {
    font-family: 'Zen Maru Gothic', sans-serif !important;
}

textarea {
    font-family: "Times New Roman", "Georgia", "Times", serif !important;
    font-size: 16px !important;
    line-height: 1.6 !important;
    letter-spacing: 0.01em !important;
    border-radius: 12px !important;
    border: 1px solid #E2E8F0 !important;
    box-shadow: 0 4px 12px rgba(15, 23, 42, 0.05) !important;
    padding: 16px !important;
}

.stAppDeployButton, footer {
    display: none !important;
}

.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #7BA7E1 0%, #9BBCE8 100%) !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 14px !important;
    box-shadow: 0 4px 0 #5E8AC7 !important;
    font-weight: 700 !important;
}
.stButton > button[kind="primary"]:active {
    transform: translateY(3px) !important;
    box-shadow: 0 1px 0 #5E8AC7 !important;
}

button[data-baseweb="tab"] {
    border-radius: 999px !important;
    padding: 6px 16px !important;
    margin-right: 6px !important;
}

.progress-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 16px;
    padding: 14px 18px;
    margin: 8px 0 18px 0;
    box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
}
.progress-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
    font-size: 14px;
}
.progress-title { font-weight: 700; color: #1E293B; }
.progress-count { font-weight: 700; color: #2563EB; }
.progress-track {
    width: 100%;
    height: 14px;
    background-color: #E2E8F0;
    border-radius: 999px;
    overflow: hidden;
}
.progress-fill {
    height: 100%;
    background: linear-gradient(90deg, #3B82F6 0%, #06B6D4 100%);
    border-radius: 999px;
    transition: width 0.5s cubic-bezier(0.4, 0, 0.2, 1);
}

@keyframes badgePop {
    0% { opacity: 0; transform: translateY(10px) scale(0.95); }
    100% { opacity: 1; transform: translateY(0) scale(1); }
}
@keyframes shimmer {
    0% { background-position: -200% 0; }
    100% { background-position: 200% 0; }
}
.badge-wrapper {
    display: flex;
    justify-content: center;
    margin-bottom: -14px;
    position: relative;
    z-index: 2;
}
.badge-card {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    background: linear-gradient(120deg, #F0F7FF 0%, #FFFFFF 45%, #F2FBF7 100%);
    background-size: 200% 100%;
    border: 1.5px solid #A8CBEF;
    border-radius: 999px;
    padding: 6px 18px 6px 8px;
    box-shadow: 0 6px 16px rgba(123, 167, 225, 0.22);
    animation: badgePop 0.6s cubic-bezier(0.22, 1, 0.36, 1) forwards, shimmer 4s linear infinite;
}
.badge-icon {
    font-size: 20px;
    width: 36px;
    height: 36px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: linear-gradient(135deg, #8ECAE6 0%, #7BA7E1 100%);
    border-radius: 50%;
    box-shadow: 0 3px 8px rgba(123, 167, 225, 0.35);
    flex-shrink: 0;
}
.badge-label {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.1em;
    color: #5E8AC7;
    line-height: 1.2;
    text-align: center;
}
.badge-title {
    font-size: 14px;
    font-weight: 700;
    color: #334155;
    line-height: 1.3;
    text-align: center;
}
</style>
""",
    unsafe_allow_html=True,
)

# ==========================================
# BBC ニュース自動取得
# ==========================================
BBC_FEEDS = {
    "Business（経済・企業）": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "Technology（テクノロジー）": "https://feeds.bbci.co.uk/news/technology/rss.xml",
    "World（国際）": "https://feeds.bbci.co.uk/news/world/rss.xml",
}


@st.cache_data(ttl=1800)  # 30分ごとに最新化
def fetch_bbc_list(feed_url: str, limit: int = 5):
    feed = feedparser.parse(feed_url)
    items = []
    for entry in feed.entries[:limit]:
        items.append({
            "title": entry.get("title", ""),
            "summary": entry.get("summary", ""),
            "link": entry.get("link", ""),
        })
    return items


def fetch_bbc_excerpt(url: str, max_paragraphs: int = 4) -> str:
    """記事URLから本文の冒頭数段落を抜き出す"""
    try:
        res = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")
        paragraphs = [p.get_text(" ", strip=True) for p in soup.select("article p")]
        clean = [p for p in paragraphs if len(p) > 40]
        if clean:
            return "\n\n".join(clean[:max_paragraphs])
    except Exception:
        pass
    return ""


# ==========================================
# Google スプレッドシート連携（復習リスト用）
# ==========================================
@st.cache_resource
def get_toeic_ws():
    creds = dict(st.secrets["gcp_service_account"])
    gc = gspread.service_account_from_dict(creds)
    sh = gc.open_by_url(st.secrets["SHEET_URL"])
    return sh.worksheet("toeic_words")


def load_words_from_sheet():
    try:
        ws = get_toeic_ws()
        rows = ws.get_all_records()
        items = []
        for idx, r in enumerate(rows, start=2):
            norm = {str(k).strip().lower(): v for k, v in r.items()}
            word = str(norm.get("word", "")).strip()
            if not word:
                continue
            items.append({
                "row_idx": idx,
                "word": word,
                "meaning": str(norm.get("meaning", "")),
                "example_en": str(norm.get("example_en", "")),
                "tags": str(norm.get("tags", "TOEIC")),
                "repetitions": int(norm.get("repetitions") or 0),
                "ease_factor": float(norm.get("ease_factor") or 2.5),
                "interval": int(norm.get("interval") or 0),
                "next_review": str(norm.get("next_review", "2000-01-01")),
            })
        return items
    except Exception as e:
        st.warning(f"スプレッドシートの読み込みに失敗しました: {e}")
        return []


def add_words_to_sheet(new_entries: list):
    """重複を除いて複数行をまとめて追加する"""
    ws = get_toeic_ws()
    existing = {item["word"].lower() for item in st.session_state.words_cache}
    rows_to_add = []
    added_words = []
    for dw, dm, ex, tags, today in new_entries:
        if dw.lower() in existing:
            continue
        rows_to_add.append([dw, dm, ex, tags, 0, 2.5, 0, today])
        existing.add(dw.lower())
        added_words.append(dw)
    if rows_to_add:
        ws.append_rows(rows_to_add)
    st.session_state.words_cache = load_words_from_sheet()
    return added_words


def update_word_review_in_sheet(row_idx: int, reps: int, ef: float, interval: int, next_review: str):
    ws = get_toeic_ws()
    ws.update(f"E{row_idx}:H{row_idx}", [[reps, round(ef, 3), interval, next_review]])
    st.session_state.words_cache = load_words_from_sheet()


# ==========================================
# ローカル辞書（toeic_epop.db）検索関数
# ==========================================
def lookup_word(query: str):
    if not os.path.exists(DB_PATH):
        return None
    q = query.strip().lower()
    if not q:
        return None

    candidates = [q]
    if q.endswith("ies") and len(q) > 3:
        candidates.append(q[:-3] + "y")
    if q.endswith("es") and len(q) > 2:
        candidates.append(q[:-2])
        candidates.append(q[:-1])
    if q.endswith("s") and not q.endswith("ss") and len(q) > 1:
        candidates.append(q[:-1])
    if q.endswith("ed") and len(q) > 2:
        candidates.append(q[:-2])
        candidates.append(q[:-1])
    if q.endswith("ing") and len(q) > 3:
        candidates.append(q[:-3])
        candidates.append(q[:-3] + "e")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    for cand in candidates:
        try:
            cur.execute(
                "SELECT word, meaning FROM dictionary WHERE LOWER(word) = ? LIMIT 1",
                (cand,),
            )
            res = cur.fetchone()
            if res:
                conn.close()
                return res
        except Exception:
            break
    conn.close()
    return None


def sm2_update(repetitions, ease_factor, interval, quality):
    if quality < 3:
        repetitions = 0
        interval = 1
    else:
        if repetitions == 0:
            interval = 1
        elif repetitions == 1:
            interval = 6
        else:
            interval = round(interval * ease_factor)
        repetitions += 1

    ease_factor = max(
        1.3, ease_factor + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    )
    next_review = (datetime.now() + timedelta(days=interval)).strftime("%Y-%m-%d")
    return repetitions, ease_factor, interval, next_review


STOP_WORDS = {
    "the", "a", "an", "in", "on", "at", "to", "for", "of", "with", "by", "from",
    "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "do", "does", "did", "and", "or", "but", "if", "that", "this", "these",
    "those", "it", "its", "they", "them", "their", "we", "our", "you", "your",
    "he", "him", "his", "she", "her", "as", "not", "will", "would", "can",
    "could", "more", "than", "about", "after", "before", "said", "says",
}


def extract_vocab(article_text: str):
    words = re.findall(r"[a-zA-Z]+", article_text.lower())
    candidates = [w for w in words if w not in STOP_WORDS and len(w) >= 5]
    counts = Counter(candidates)

    results = []
    seen = set()
    for word, cnt in counts.most_common(25):
        hit = lookup_word(word)
        if hit:
            dw, dm = hit
            if dw not in seen:
                seen.add(dw)
                results.append((dw, dm, cnt))
    return results


def get_due_words():
    today = datetime.now().strftime("%Y-%m-%d")
    due = [w for w in st.session_state.words_cache if w["next_review"] <= today]
    due.sort(key=lambda x: (x["next_review"], x["row_idx"]))
    return due


# ==========================================
# Gemini API 呼び出し
# ==========================================
def generate_part7_with_gemini(article_text: str, api_key: str):
    client = genai.Client(api_key=api_key)
    prompt = f"""以下の英語記事をもとに、TOEIC Part 7（新聞記事問題）を再現してください。

【出力形式】
1. 設問（3問：主旨問題・詳細確認・言い換え問題、各4択 A〜D）
2. 正解と根拠となる英文の抜粋
3. 記事中の重要表現と、設問で使われたパラフレーズ（言い換え）の対応表（Markdownテーブル）

【記事】
{article_text.strip()}
"""
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
    )
    return response.text


# ==========================================
# UI構築
# ==========================================
if "words_cache" not in st.session_state:
    st.session_state.words_cache = load_words_from_sheet()

due_words = get_due_words()
due_count = len(due_words)

with st.sidebar:
    st.header("学習状況")
    api_key = st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", ""))
    if api_key:
        st.success("✅ Gemini API連携中")
    else:
        st.warning("⚠️ APIキーが未設定です")
    st.divider()
    st.metric("今日の復習待ち単語", f"{due_count} 語")
    st.caption("保存先: Google スプレッドシート (toeic_words)")
    if st.button("🔄 シートから再読み込み", use_container_width=True):
        st.session_state.words_cache = load_words_from_sheet()
        st.rerun()

st.title("TOEIC新聞記事対策")

done_count = st.session_state.today_done
total_count = due_count + done_count

if total_count > 0:
    progress_pct = int((done_count / total_count) * 100)
    status_text = f"今日の復習：{total_count}語中 {done_count}語完了 ({progress_pct}%)"
else:
    progress_pct = 100
    status_text = "🎉 ノルマ達成！"

if progress_pct == 100:
    badge_text = f"{total_count} 語習得！" if total_count > 0 else "おさらい完了！"
    st.markdown(
        f"""
        <div class="badge-wrapper">
            <div class="badge-card">
                <div class="badge-icon">🏆</div>
                <div>
                    <div class="badge-label">TODAY'S GOAL CLEAR</div>
                    <div class="badge-title">{badge_text}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown(
    f"""
<div class="progress-card">
    <div class="progress-header">
        <span class="progress-title">📈 今日の学習進捗</span>
        <span class="progress-count">{status_text}</span>
    </div>
    <div class="progress-track">
        <div class="progress-fill" style="width: {progress_pct}%;"></div>
    </div>
</div>
""",
    unsafe_allow_html=True,
)

tab1, tab2, tab3 = st.tabs(
    ["📰 記事＆問題生成", f"🎯 穴埋め復習 ({due_count})", "🔍 辞書検索"]
)

# --- タブ1：BBC記事自動読み込み ＆ 単語抽出 ＆ Part 7問題生成 ---
with tab1:
    with st.expander("📡 BBCの最新記事を自動で読み込む", expanded=True):
        col_cat, col_btn = st.columns([2, 1])
        with col_cat:
            cat_name = st.selectbox(
                "ジャンルを選択",
                list(BBC_FEEDS.keys()),
                label_visibility="collapsed",
            )
        with col_btn:
            if st.button("🔄 一覧を取得", use_container_width=True):
                fetch_bbc_list.clear()

        articles = fetch_bbc_list(BBC_FEEDS[cat_name], limit=5)
        if articles:
            titles = [a["title"] for a in articles]
            picked_title = st.selectbox("記事を選ぶ", titles)
            picked = next(a for a in articles if a["title"] == picked_title)
            if st.button("📥 この記事の冒頭を読み込む", use_container_width=True):
                with st.spinner("BBCから本文を読み込み中..."):
                    excerpt = fetch_bbc_excerpt(picked["link"], max_paragraphs=4)
                    st.session_state["article_text"] = excerpt or picked["summary"]
                    st.session_state["article_link"] = picked["link"]
                    st.rerun()
        else:
            st.warning("記事一覧を取得できませんでした。時間をおいて再度お試しください。")

    default_article = (
        "Global renewable energy capacity expanded at a record pace last year,"
        " according to a new report published by the International Energy Agency."
        " Analysts noted that declining manufacturing costs and stronger"
        " government subsidies accelerated the transition away from fossil fuels."
        " However, supply chain disruptions and rising interest rates remain"
        " significant obstacles for major infrastructure projects across Europe"
        " and North America."
    )
    if "article_text" not in st.session_state:
        st.session_state["article_text"] = default_article

    article_in = st.text_area(
        "BBCなどの英語記事（自動読み込み後に手動で編集もOK）",
        key="article_text",
        height=180,
    )
    if st.session_state.get("article_link"):
        st.caption(f"出典: [BBC News で全文を読む]({st.session_state['article_link']})")

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("📖 単語を抽出する", use_container_width=True):
            vocab = extract_vocab(article_in)
            st.session_state["extracted_vocab"] = vocab

    with col_b:
        if st.button("✨ Part 7問題を生成", type="primary", use_container_width=True):
            if not api_key:
                st.error("Secrets に GEMINI_API_KEY が設定されていません。")
            elif not article_in.strip():
                st.warning("記事を入力してください。")
            else:
                with st.spinner("GeminiがPart 7問題を作成中..."):
                    try:
                        result = generate_part7_with_gemini(article_in, api_key)
                        st.session_state["part7_result"] = result
                    except Exception as e:
                        st.error(f"エラーが発生しました: {e}")

    if "extracted_vocab" in st.session_state:
        vocab = st.session_state["extracted_vocab"]
        if vocab:
            st.subheader("抽出された単語")
            word_options = [w for w, _, _ in vocab]
            selected = st.multiselect(
                "復習リストに登録する単語を選択",
                options=word_options,
                default=word_options[:3],
            )
            if st.button("📌 選択した単語を復習登録", use_container_width=True):
                sentences = re.split(r"(?<=[.!?])\s+", article_in.strip())
                today = datetime.now().strftime("%Y-%m-%d")
                entries = []
                for w in selected:
                    hit = lookup_word(w)
                    if not hit:
                        continue
                    dw, dm = hit
                    ex = next(
                        (
                            s.strip()
                            for s in sentences
                            if re.search(rf"\b{re.escape(w)}\w*", s, re.IGNORECASE)
                        ),
                        "",
                    )
                    entries.append((dw, dm, ex, "TOEIC,Part7,BBC", today))
                added = add_words_to_sheet(entries)
                if added:
                    st.toast(f"登録しました: {', '.join(added)}")
                    st.rerun()
                else:
                    st.info("すでにすべて登録済みです。")

            with st.expander("抽出単語の意味一覧を見る"):
                for dw, dm, cnt in vocab:
                    st.markdown(f"- **{dw}** ({cnt}回): {dm}")

    if "part7_result" in st.session_state:
        st.divider()
        st.subheader("📝 生成された Part 7 問題")
        st.markdown(st.session_state["part7_result"])

# --- タブ2：穴埋めクイズ（SM-2忘却曲線） ---
with tab2:
    if not due_words:
        st.success("🎉 今日の復習はすべて完了しました！記事タブから新しい単語を追加できます。")
    else:
        item = due_words[0]
        row_idx = item["row_idx"]
        word = item["word"]
        meaning = item["meaning"]
        ex_en = item["example_en"]
        reps = item["repetitions"]
        ef = item["ease_factor"]
        interval = item["interval"]

        st.info(f"**【意味】** {meaning}")
        if ex_en:
            blank = re.sub(rf"\b{re.escape(word)}\w*", "____", ex_en, flags=re.IGNORECASE)
            st.markdown(f"### {blank}")
        else:
            st.markdown("（例文なし：意味から英語を答えてください）")

        with st.form(key=f"quiz_form_{row_idx}_{word}"):
            user_ans = st.text_input("空欄に入る英語を入力", placeholder="例: expand")
            submitted = st.form_submit_button("回答する", type="primary", use_container_width=True)

        if submitted:
            is_correct = user_ans.strip().lower() == word.lower()
            quality = 4 if is_correct else 1
            new_reps, new_ef, new_int, new_date = sm2_update(reps, ef, interval, quality)

            update_word_review_in_sheet(row_idx, new_reps, new_ef, new_int, new_date)
            st.session_state.today_done += 1

            if is_correct:
                st.success(f"✅ 正解！ (**{word}**)\n\n例文: {ex_en}")
            else:
                st.error(f"❌ 不正解... 正解は **{word}**\n\n例文: {ex_en}")
            st.caption(f"次回復習日: {new_date} ({new_int}日後)")
            if st.button("次の問題へ →", use_container_width=True):
                st.rerun()

# --- タブ3：辞書検索 ---
with tab3:
    q = st.text_input("検索したい英単語を入力", placeholder="例: negotiate, expanded, obstacles")
    if q:
        res = lookup_word(q)
        if res:
            st.subheader(res[0])
            st.write(res[1])
        else:
            st.warning(f"「{q}」は辞書に見つかりませんでした。")
