# LinkTree — 個人品牌連結頁

正式網址：https://link.yasendo.com （Cloudflare，2026-12-08 起）
舊網址：https://terrgff8.github.io/LinkTree/ （GitHub Pages，照常運作；路徑大小寫敏感）

Linktree 式個人名片＋落地頁。純靜態 HTML/CSS/JS，無框架、無建置步驟。
視覺：參考 SpaceX 官網（2026-12 版）的版面語言 — 純黑底、滿版影像、白色實心按鈕、細線清單。影像全部是自己的貓照與網站截圖，火星由程式算出，沒有使用 SpaceX 的圖片、字型檔或標誌。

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

## 新增／修改內容

文字與連結全部直接寫在 **`index.html`**，沒有 JS 會覆寫。

- 大圖區塊：`<section class="scene">`，桌機文字預設在左，加 `scene--right` 放右邊
- 清單：`.manifest` 裡的 `<li><a class="row">…</a></li>`，複製一段改內容即可
- Instagram、Email、LINE 在首屏小方塊與底部清單各有一份，要一起改
- `mailto:` / `tel:` 連結不要加 `target`

**改了中文字之後要重切字型**，否則新字會變成系統字型：

```
python render/font.py
```

需要 Python 的 fontTools；字型來源預設是 `../ig-posts/fonts/src/LINESeedTW_TTF_Rg.ttf`（LINE Seed TW，SIL OFL 1.1），也可以把路徑當參數傳入。LINE Seed 沒有「・」，該字固定用系統字型。

## 影像

`assets/scenes/` 由 `render/scenes.py` 產生（需要 numpy、scipy、Pillow）。`-m` 給直式畫面，`-d` 給橫式畫面。

- 全部重算：`python render/scenes.py`；只算一種：`python render/scenes.py hero`（另有 adoption、shop、sites、thumbs）
- 原圖與去背遮罩放在 `render/src/`，只留在本機，不進版控也不部署
- 首頁是蛋餅，找家區是皮諾可，商城區是暮暮

## 動效

- 首屏進場與捲動淡入都是 CSS，`js/main.js` 只負責在區塊進入畫面時切換 class
- JS 沒載入時內容照常顯示；`prefers-reduced-motion: reduce` 時全部關閉
- 全站無音效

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
