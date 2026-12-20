import os
import re
import sqlite3
from collections import Counter
from datetime import datetime, timedelta

from google import genai
import streamlit as st

# ==========================================
# 基本設定
# ==========================================
DB_PATH = "toeic_epop.db"

st.set_page_config(page_title="TOEIC新聞記事対策", page_icon="📘", layout="wide")
# 今日の進捗カウンター（初回だけ0で作成）
if "today_done" not in st.session_state:
  st.session_state.today_done = 0
if "celebrated_today" not in st.session_state:
    st.session_state.celebrated_today = False

    # 満タンになったときに特別なバッジカードを表示

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Zen+Maru+Gothic:wght@500;700&display=swap');

/* アプリ全体（タイトル・ボタン・タブなど）は可愛くて読みやすい丸ゴシック */
.stApp, h1, h2, h3, h4, h5, h6, p, label, input, button,
[data-testid="stMarkdownContainer"] p,
[data-testid="stTab"] div {
    font-family: 'Zen Maru Gothic', sans-serif !important;
}

/* 記事の入力欄（textarea）だけ実際のTOEIC本番に近いセリフ体に */
textarea {
    font-family: "Times New Roman", "Georgia", "Times", serif !important;
    font-size: 16px !important;
    line-height: 1.6 !important;
    letter-spacing: 0.01em !important;
}
/* 右上のDeployボタンや不要なヘッダー装飾をスッキリさせる */
.stAppDeployButton, footer {
    display: none !important;
}

/* プライマリボタンをDuolingo風の立体ボタンにする */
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

/* ボタンを押した瞬間に沈み込ませる */
.stButton > button[kind="primary"]:active {
    transform: translateY(3px) !important;
    box-shadow: 0 1px 0 #1D4ED8 !important;
}

/* 記事の入力欄を少し浮いたペーパー風カードにする */
textarea {
    border-radius: 12px !important;
    border: 1px solid #E2E8F0 !important;
    box-shadow: 0 4px 12px rgba(15, 23, 42, 0.05) !important;
    padding: 16px !important;
}

/* タブをカプセル型（ピル型）に近づける */
button[data-baseweb="tab"] {
    border-radius: 999px !important;
    padding: 6px 16px !important;
    margin-right: 6px !important;
}

/* プログレスバーを囲む白カード */
.progress-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 16px;
    padding: 14px 18px;
    margin: 8px 0 18px 0;
    box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
}

/* 上段のテキスト配置 */
.progress-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
    font-size: 14px;
}

.progress-title {
    font-weight: 700;
    color: #1E293B;
}

.progress-count {
    font-weight: 700;
    color: #2563EB;
}

/* バーの背景（トラック） */
.progress-track {
    width: 100%;
    height: 14px;
    background-color: #E2E8F0;
    border-radius: 999px;
    overflow: hidden;
}

/* 伸びるグラデーション部分 */
.progress-fill {
    height: 100%;
    background: linear-gradient(90deg, #3B82F6 0%, #06B6D4 100%);
    border-radius: 999px;
    transition: width 0.5s cubic-bezier(0.4, 0, 0.2, 1);
}

/* バッジカードがふわっと出るアニメーション */
@keyframes badgePop {
    0% {
        opacity: 0;
        transform: translateY(10px) scale(0.95);
    }
    100% {
        opacity: 1;
        transform: translateY(0) scale(1);
    }
}

/* 光沢がスッと流れるアニメーション */
@keyframes shimmer {
    0% { background-position: -200% 0; }
    100% { background-position: 200% 0; }
}

/* バッジを中央に配置するためのラッパー */
.badge-wrapper {
    display: flex;
    justify-content: center;
    margin-bottom: -14px; /* プログレスバーのカードに少し重ねる（離したい場合は 8px などに） */
    position: relative;
    z-index: 2;
}

/* 達成バッジ本体（丸っこいカプセル型） */
.badge-card {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    background: linear-gradient(120deg, #F0F7FF 0%, #FFFFFF 45%, #F2FBF7 100%);
    background-size: 200% 100%;
    border: 1.5px solid #A8CBEF;
    border-radius: 999px; /* 完全に丸っこくする */
    padding: 6px 18px 6px 8px;
    box-shadow: 0 6px 16px rgba(123, 167, 225, 0.22);
    animation: badgePop 0.6s cubic-bezier(0.22, 1, 0.36, 1) forwards,
               shimmer 4s linear infinite;
}

/* 左側のメダル風アイコン（コンパクトに） */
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

/* バッジ内のテキストを中央揃え＆周りのふんわりした丸ゴシックに合わせる */
.badge-label {
    font-family: 'Zen Maru Gothic', sans-serif !important;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.1em;
    color: #5E8AC7;
    line-height: 1.2;
    text-align: center;
}

.badge-title {
    font-family: 'Zen Maru Gothic', sans-serif !important;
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
# データベース・ロジック関数
# ==========================================
def ensure_tables():
  """wordsテーブルが無ければ作成する"""
  conn = sqlite3.connect(DB_PATH)
  cur = conn.cursor()
  cur.execute("""
        CREATE TABLE IF NOT EXISTS words (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word TEXT UNIQUE NOT NULL,
            meaning TEXT NOT NULL,
            example_en TEXT,
            example_ja TEXT,
            tags TEXT DEFAULT 'TOEIC',
            repetitions INTEGER DEFAULT 0,
            ease_factor REAL DEFAULT 2.5,
            interval INTEGER DEFAULT 0,
            next_review TEXT NOT NULL
        )
    """)
  cur.execute("""
        CREATE TABLE IF NOT EXISTS dictionary (
            word TEXT PRIMARY KEY,
            meaning TEXT NOT NULL
        )
    """)
  conn.commit()
  conn.close()


def lookup_word(query: str):
  """辞書テーブルから単語を検索（原形候補も自動で試す）"""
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
    cur.execute(
        "SELECT word, meaning FROM dictionary WHERE LOWER(word) = ? LIMIT 1",
        (cand,),
    )
    res = cur.fetchone()
    if res:
      conn.close()
      return res
  conn.close()
  return None


def sm2_update(repetitions, ease_factor, interval, quality):
  """忘却曲線（SM-2）アルゴリズム"""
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
    "the",
    "a",
    "an",
    "in",
    "on",
    "at",
    "to",
    "for",
    "of",
    "with",
    "by",
    "from",
    "is",
    "are",
    "was",
    "were",
    "be",
    "been",
    "being",
    "have",
    "has",
    "had",
    "do",
    "does",
    "did",
    "and",
    "or",
    "but",
    "if",
    "that",
    "this",
    "these",
    "those",
    "it",
    "its",
    "they",
    "them",
    "their",
    "we",
    "our",
    "you",
    "your",
    "he",
    "him",
    "his",
    "she",
    "her",
    "as",
    "not",
    "will",
    "would",
    "can",
    "could",
    "more",
    "than",
    "about",
    "after",
    "before",
    "said",
    "says",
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


def get_due_count():
  conn = sqlite3.connect(DB_PATH)
  cur = conn.cursor()
  today = datetime.now().strftime("%Y-%m-%d")
  cur.execute("SELECT COUNT(*) FROM words WHERE next_review <= ?", (today,))
  count = cur.fetchone()[0]
  conn.close()
  return count


def get_next_quiz():
  conn = sqlite3.connect(DB_PATH)
  cur = conn.cursor()
  today = datetime.now().strftime("%Y-%m-%d")
  cur.execute(
      """
        SELECT id, word, meaning, example_en, repetitions, ease_factor, interval
        FROM words
        WHERE next_review <= ?
        ORDER BY next_review ASC, id ASC
        LIMIT 1
    """,
      (today,),
  )
  row = cur.fetchone()
  conn.close()
  return row


# ==========================================
# Gemini API 呼び出し（Part 7問題生成）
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
ensure_tables()

import os
import signal
import time

# サイドバー（APIキー入力＆学習状況）
with st.sidebar:
  st.header("学習状況")
  api_key = st.secrets.get(
      "GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", "")
  )
  if api_key:
    st.success("✅ Gemini API連携中")
  else:
    st.warning("⚠️ APIキーが未設定です")
  st.divider()
  due_count = get_due_count()
  st.metric("今日の復習待ち単語", f"{due_count} 語")
  st.caption("DB: toeic_epop.db (ローカル保存)")
  st.divider()
  if st.button("🛑 アプリを終了する", use_container_width=True):
    st.warning("アプリを終了しています...")
    time.sleep(1)
    os.kill(os.getpid(), signal.SIGTERM)

st.title("TOEIC新聞記事対策")

# ==========================================
# 今日の復習プログレスバー
# ==========================================
# 1. まず計算する
due_count = get_due_count()
done_count = st.session_state.today_done
total_count = due_count + done_count

if total_count > 0:
  progress_pct = int((done_count / total_count) * 100)
  status_text = (
      f"今日の復習：{total_count}語中 {done_count}語完了 ({progress_pct}%)"
  )
else:
  progress_pct = 100
  status_text = "🎉 ノルマ達成！"

# 2. バッジをプログレスバーの「上」に表示（テスト時は if True: のままでOK）
if progress_pct == 100:
    if total_count > 0:
        badge_text = f"{total_count} 語習得！"
    else:
        badge_text = "おさらい完了！"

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

# 3. その下にプログレスバーを表示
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
    ["📰 記事＆Part 7問題生成", "🎯 穴埋めクイズ（復習）", "🔍 辞書検索"]
)

# --- タブ1：記事から単語抽出 ＆ GeminiでPart 7問題生成 ---
with tab1:
  default_article = (
      "Global renewable energy capacity expanded at a record pace last year,"
      " according to a new report published by the International Energy Agency."
      " Analysts noted that declining manufacturing costs and stronger"
      " government subsidies accelerated the transition away from fossil fuels."
      " However, supply chain disruptions and rising interest rates remain"
      " significant obstacles for major infrastructure projects across Europe"
      " and North America."
  )
  article_in = st.text_area(
      "BBCなどの英語記事を貼り付け", value=default_article, height=160
  )

  col_a, col_b = st.columns(2)
  with col_a:
    if st.button("📖 単語を抽出する（ローカル辞書）", use_container_width=True):
      vocab = extract_vocab(article_in)
      st.session_state["extracted_vocab"] = vocab

  with col_b:
    if st.button(
        "✨ Part 7問題を生成する（Gemini API）",
        type="primary",
        use_container_width=True,
    ):
      if not api_key:
        st.error(
            "左のサイドバーに **Gemini APIキー** を入力してください。"
        )
      elif not article_in.strip():
        st.warning("記事を入力してください。")
      else:
        with st.spinner("GeminiがPart 7問題を作成中..."):
          try:
            result = generate_part7_with_gemini(article_in, api_key)
            st.session_state["part7_result"] = result
          except Exception as e:
            st.error(f"エラーが発生しました: {e}")

  # 抽出された単語とワンクリック登録UI
  if "extracted_vocab" in st.session_state:
    vocab = st.session_state["extracted_vocab"]
    if vocab:
      st.subheader("抽出された単語")
      word_options = [w for w, _, _ in vocab]
      selected = st.multiselect(
          "復習リスト（忘却曲線）に登録する単語を選択",
          options=word_options,
          default=word_options[:3],
      )
      if st.button("📌 選択した単語を例文付きで復習登録"):
        sentences = re.split(r"(?<=[.!?])\s+", article_in.strip())
        today = datetime.now().strftime("%Y-%m-%d")
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        added = []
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
          cur.execute(
              """
                        INSERT OR IGNORE INTO words (word, meaning, example_en, example_ja, tags, next_review)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """,
              (dw, dm, ex, "", "TOEIC,Part7,BBC", today),
          )
          added.append(dw)
        conn.commit()
        conn.close()
        st.success(f"復習リストに登録しました: {', '.join(added)}")

      with st.expander("抽出単語の意味一覧を見る"):
        for dw, dm, cnt in vocab:
          st.markdown(f"- **{dw}** ({cnt}回): {dm}")

  # Geminiが生成したPart 7問題を表示
  if "part7_result" in st.session_state:
    st.divider()
    st.subheader("📝 生成された Part 7 問題")
    st.markdown(st.session_state["part7_result"])

# --- タブ2：穴埋めクイズ（SM-2忘却曲線） ---
with tab2:
  row = get_next_quiz()
  if not row:
    st.success(
        "🎉 今日の復習はすべて完了しました！記事タブから新しい単語を追加できます。"
    )
  else:
    wid, word, meaning, ex_en, reps, ef, interval = row
    st.info(f"**【意味】** {meaning}")

    if ex_en:
      blank = re.sub(
          rf"\b{re.escape(word)}\w*", "____", ex_en, flags=re.IGNORECASE
      )
      st.markdown(f"### {blank}")
    else:
      st.markdown("（例文なし：意味から英語を答えてください）")

    with st.form(key=f"quiz_form_{wid}"):
      user_ans = st.text_input("空欄に入る英語を入力", placeholder="例: expand")
      submitted = st.form_submit_button("回答する", type="primary")

    if submitted:
      is_correct = user_ans.strip().lower() == word.lower()
      quality = 4 if is_correct else 1
      new_reps, new_ef, new_int, new_date = sm2_update(
          reps, ef, interval, quality
      )

      conn = sqlite3.connect(DB_PATH)
      cur = conn.cursor()
      cur.execute(
          """
                UPDATE words
                SET repetitions = ?, ease_factor = ?, interval = ?, next_review = ?
                WHERE id = ?
            """,
          (new_reps, new_ef, new_int, new_date, wid),
      )
      conn.commit()
      conn.close()

      st.session_state.today_done += 1

      if is_correct:
        st.success(f"✅ 正解！ (**{word}**)\n\n例文: {ex_en}")
      else:
        st.error(f"❌ 不正解... 正解は **{word}**\n\n例文: {ex_en}")
      st.caption(f"次回復習日: {new_date} ({new_int}日後)")
      st.button("次の問題へ →")

# --- タブ3：辞書検索 ---
with tab3:
  q = st.text_input(
      "検索したい英単語を入力", placeholder="例: negotiate, expanded, obstacles"
  )
  if q:
    res = lookup_word(q)
    if res:
      st.subheader(res[0])
      st.write(res[1])
    else:
      st.warning(f"「{q}」は辞書に見つかりませんでした。")

#streamlit run toeic_app.py