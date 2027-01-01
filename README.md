# LinkTree — 個人品牌連結頁

正式網址：https://link.yasendo.com （Cloudflare，2026-12-08 起）
舊網址：https://terrgff8.github.io/LinkTree/ （GitHub Pages，照常運作；路徑大小寫敏感）

Linktree 式個人名片＋落地頁。純靜態 HTML/CSS/JS，無框架、無建置步驟。
視覺：SpaceX 官網的美術語言（黑、白、冷灰；細工程字＋等寬字標籤；2px 直角），加上實體材質。只用風格，不放太空題材。

## 維護方式

直接編輯檔案 → `git push`（更新 GitHub Pages）→ `npx wrangler deploy`（更新 link.yasendo.com）。兩邊都要做，否則內容會不一致。

### 已移除：瀏覽器後台（2026-09-06）

原本有 `admin.html` / `setup.html` 可以免 git 改內容，已整組移除，連同首頁右下角的幽靈鎖頭入口。

移除原因：那個設計把一把 **GitHub fine-grained PAT（對本 repo 有 Contents 讀寫）** 加密後寫成
`auth.json`，而 GitHub Pages 會公開供應這個檔—— 任何人都能下載它離線破密碼，成功就拿到寫入權。
把 repo 轉私有也沒用，Pages 照樣供應。實際使用頻率又極低（穩定期 5 週只用2 次），
不值得為它永久背一個公開的加密 token 檔。

❗ `auth.json` 雖然已從工作區刪除，**git 歷史裡的副本永遠拿不掉**。唯一有效的補救是
到 GitHub 把那把 PAT **Revoke**（Settings → Developer settings → Personal access tokens →
Fine-grained tokens）。撤銷後舊檔就只是一坨廢字串。

## 新增／修改連結

編輯 **`index.html`** 的 `#link-list`。連結直接寫在 HTML，搜尋引擎不跑 JS 也讀得到；`js/main.js` 只補上圖示。複製一段 `<li>`、改內容、存檔即可：

```html
<li>
  <a class="link-card" data-icon="github" href="https://github.com/terrgff8" target="_blank" rel="noopener">
    <span class="link-card__text">
      <span class="link-card__label">GITHUB</span>
      <span class="link-card__sublabel">code &amp; projects</span>
    </span>
  </a>
</li>
```

- `data-icon` 可用 github / x / instagram / youtube / mail / line / globe / file / link，打錯或留空用預設鏈結圖示
- 白底強調款：class 寫成 `link-card is-highlight`（最多一個）
- `mailto:` / `tel:` 連結不要加 `target`

## 排版：一個螢幕看完全部項目

硬規格：不捲動就要看到全部連結，含 IG 內建瀏覽器（約 390×664）與小手機（320×520）。

- 10 個連結排成 5 列：第 1 個整列、第 2～3 個兩欄、第 4 個整列、第 5～7 個三欄、第 8～10 個三欄。欄位由 `css/main.css` 的 `#link-list li:nth-child()` 決定，增減連結時要一起調整
- 文字與圖示一律置中；前 4 個不顯示圖示，第 5 個起圖示在上、文字在下
- 列高與字級跟著螢幕高度縮放，數值在 `css/tokens.css`（`--bar`、`--pair`、`--tile`）
- 三欄格子的名稱最多約 7 個中文字，再長會超出

## 材質

`assets/surface/` 的兩張貼圖由 `render/surface.py` 算出來（需要 numpy、scipy、Pillow）：

- `layup`：背景。七層黑色單向纖維薄片交疊，每層方向不同，左上主光、右下補光，薄片邊緣有受光與落影
- `blasted`：方框表面的噴砂顆粒，可無縫拼貼；每個方框取不同位置，避免看出重複。白色方框用同一張貼圖疊白

重算：`python render/surface.py`，只算一張就加名稱，例如 `python render/surface.py layup`。方框的倒角與落影在 `css/main.css` 的 `.link-card::before`。

## 字型

中文 LINE Seed TW（SIL OFL 1.1，只切用到的字）、英數 Barlow、標籤 Roboto Mono。

**改了中文字之後要重切字型**，否則新字會變成系統字型：

```
python render/font.py
```

需要 Python 的 fontTools；字型來源預設是 `../ig-posts/fonts/src/LINESeedTW_TTF_Rg.ttf`，也可以把路徑當參數傳入。LINE Seed 沒有「・」，該字固定用系統字型。

## 動效

- 連結卡開場從左右隨機一側水平飛入（`js/motion.js` 的 `cardFlyInVars()`：0.36s、`expo.out`、間隔 0.035s）
- 全站**無音效**
- `prefers-reduced-motion: reduce` 時動畫全部關閉

### 已移除：音效與「首次手勢重播」

原本有 `js/audio.js` + `assets/whoosh.mp3`，並在首次使用者手勢時解鎖音訊、帶著風切音重播一次卡片飛入。

該設計有嚴重副作用：使用者**第一次點連結**時，`pointerdown` 觸發重播，`gsap.from()` 會在按下的當下把卡片瞬間移出畫面，`click` 因此不成立 —— 表現為「第一下沒反應，要點第二下」。2026-07-31 連同音效整組移除。

## 換文案／頭像

編輯 **`js/profile.js`**：
- `name` — 姓名（也會套進分頁標題與頁尾版權）
- `tagline` — 標語
- `bio` — 簡介（`
` 換行）
- `initial` — 頭像缺圖時的姓名縮寫

不要改 `index.html` 裡的 `.name` / `.tagline` / `.bio`：`js/main.js` 載入後會用 `PROFILE`
覆寫這三個元素，改了也會被蓋掉。

頭像檔：直接換掉 `assets/avatar.jpg`。

## 本機預覽

```
python -m http.server 8123
```
開 http://localhost:8123

## 重新部署

改完檔案後：

```
git add -A
git commit -m "update links"
git push
```

GitHub Pages 會在 push 後約 1 分鐘自動更新。

接著在本資料夾執行 `npx wrangler deploy`（需登入擁有 yasendo.com 的 Cloudflare 帳號），
依 `wrangler.jsonc` 把整個資料夾當靜態檔部署到 link.yasendo.com；`.assetsignore` 排除 `.git`、README 與設定檔。
