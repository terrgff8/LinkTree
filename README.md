# LinkTree — 個人品牌連結頁

正式網址：https://link.yasendo.com （Cloudflare，2026-12-08 起）
舊網址：https://terrgff8.github.io/LinkTree/ （GitHub Pages，照常運作；路徑大小寫敏感）

Linktree 式個人名片＋落地頁。純靜態 HTML/CSS/JS，無框架、無建置步驟。
視覺：Ludens（Kojima Productions）工程美學 — 鈦白 65 / 碳黑 25 / 工業金 10 / 氧氣藍 2。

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

編輯 **`index.html`** 的 `#link-list`。連結直接寫在 HTML，搜尋引擎不跑 JS 也讀得到；`js/main.js` 只補上外殼與圖示。複製一段 `<li>`、改內容、存檔即可：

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
- 金底強調款：class 寫成 `link-card is-highlight`（最多一個）
- `mailto:` / `tel:` 連結不要加 `target`
- `js/links.js` 已停用（頁面不再載入），改它不會生效

## 材質

參考 Ludens 實體裝甲：白漆硬殼底板、滲墨板縫、沉頭螺絲、碳纖維按鈕（2×2 斜紋）、做舊黃銅圖示圓盤、消光黑橡膠頂欄。`assets/mat/` 的貼圖全由 `materials/render.py` 算出來（需要 Python 的 numpy、scipy、Pillow，字型用 Windows 內建 Bahnschrift）。

- 全部重算：`python materials/render.py`（約 1 分鐘）；只算一種：`python materials/render.py discs`
- 底板分三塊：`MIDDLE`、`LEFT`、`RIGHT`，板縫、凹槽、螺絲、條碼都列在裡面，每一片裝甲形狀都不同，不要用重複鋪貼；座標原點是第一張連結卡的正上方中央
- 手機載 `hull-narrow`（同一張圖的中央 480px），桌機載 `hull`，寬過 1440px 再加 `hull-left`、`hull-right`
- `js/light.js` 把底板對齊連結區，並讓黃銅卡的反光跟著捲動移動
- 頭像是黑玻璃顯示螢幕（`screen` 貼圖＋CSS 像素格），不要加金屬框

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
