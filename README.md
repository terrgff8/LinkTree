# LinkTree — 個人品牌連結頁

正式網址：https://terrgff8.github.io/LinkTree/ （路徑大小寫敏感）

Linktree 式個人名片＋落地頁。純靜態 HTML/CSS/JS，無框架、無建置步驟。
視覺：Ludens（Kojima Productions）工程美學 — 鈦白 65 / 碳黑 25 / 工業金 10 / 氧氣藍 2。

## 後台（免 git 直接改）

- 後台網址：`https://terrgff8.github.io/LinkTree/admin.html`（也可從首頁右下角的鎖頭圖示進，平時近乎隱形）
- 首次設定：開 `https://terrgff8.github.io/LinkTree/setup.html`，照頁面步驟建 fine-grained PAT（只限本 repo、只有 Contents 讀寫）→ 設帳密 → 加密寫入
- 登入後可：改名稱／標語／簡介／頭像縮寫、上傳大頭貼、編輯／新增／刪除／排序所有連結
- 修改生效時間：1–10 分鐘（GitHub Pages 建置＋CDN 快取），手機請重新整理
- **換密碼／疑似外洩**：重跑 setup.html 並**貼一把新 PAT**，完成後到 GitHub 撤銷舊 PAT — 只改密碼不換 PAT 等於沒換鎖（舊加密檔永遠留在 git 歷史）
- PAT 到期：同上，重跑 setup.html
- 安全模型：`auth.json` 是公開的加密檔，防線在密碼強度 — 用 setup 頁產生的隨機密碼（約 117 bits）最穩

## 新增／修改連結（手動方式）

也可以直接編輯 **`js/links.js`**（注意：後台管理格式，鍵要雙引號）。複製一個物件、改內容、存檔即可：

```js
{
  label: "GITHUB",              // 必填，會渲染成全大寫
  sublabel: "code & projects",  // 選填，按鈕下方小字
  url: "https://github.com/terrgff8",  // 必填
  icon: "github",               // 選填：github / x / instagram / youtube /
                                //       mail / globe / file / link
  highlight: false              // true = 金底強調款（最多一個）
}
```

- 缺 `url` 的項目會被跳過（console 有警告）
- `icon` 打錯或留空自動用預設鏈結圖示
- `mailto:` / `tel:` 連結不會開新分頁

## 動效與音效

- 連結卡開場從左右隨機一側水平飛入（`js/motion.js` 的 `cardFlyInVars()`：0.36s、`expo.out`、間隔 0.035s）
- 瀏覽器禁止使用者互動前播聲音，所以開場飛入是靜音的；**首次點擊／按鍵**會解鎖音訊並帶著風切音重播一次飛入
- 音效檔：`assets/whoosh.mp3`（7.4 KB）。載入或解碼失敗時，`js/audio.js` 會自動改用內建的 Web Audio 合成音，畫面行為不變
- `prefers-reduced-motion: reduce` 時全部關閉（不動畫也不出聲）

### 音效來源

`assets/whoosh.mp3` 剪自 OpenGameArt「[Wierd Whooshes](https://opengameart.org/content/wierd-whooshes)」（作者 bosslevelaudio），以 **CC0** 授權取用（該投稿同時提供多種授權，CC0 為其中之一，不要求標註）。本檔經裁切、降 3 個半音（維持原長度）、低頻 +4dB / 高頻 −3dB、正規化與淡出處理。

## 換文案／頭像

編輯 `index.html`：
- `<h1 class="name">` — 姓名
- `<p class="tagline">` — 標語
- `<p class="bio">` — 簡介
- `.avatar-frame` SVG 裡的 `YN` — 姓名縮寫（或整個換成 `<img>`）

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

## 自訂網域（未來選配）

1. 在 repo 根目錄加 `CNAME` 檔，內容一行：你的網域（例 `links.example.tw`）
2. DNS 加 CNAME 記錄指向 `terrgff8.github.io`
3. repo Settings → Pages → Custom domain 填入同網域並勾 Enforce HTTPS
