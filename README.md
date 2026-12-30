# Taiwan exam catalogue • 臺灣考卷目錄

Turn one saved listing from exam.naer.edu.tw into JSON or collect a bounded
range of listing pages. The program records PDF links without opening them.

[Examples](examples) · [Dependencies](requirements.txt)

## 先試一頁 · Offline preview

Use Python 3.9+ in a virtual environment. The last command works offline and
prints a single synthetic record without touching an existing `data.json`.

```sh
git clone https://github.com/voidful/exam-tw-crawler.git
cd exam-tw-crawler
python -m pip install -r requirements.txt
python main.py --html examples/page.html --page 1
```

範例有試卷、沒有答案，結果會保留整筆資料，`下載答案` 是 JSON 的 `null`。
只有答案時，`下載試卷` 也同樣用 `null`。`--html` 讀取 UTF-8 檔案，只把結果印到終端機。
若想保存預覽，請另存新檔，避免把既有的線上進度蓋掉。

## Save an online range • 線上擷取

The next commands contact the site. Check the current usage rules and page layout
first. Start small and stop if the service is busy. Running `python main.py`
without options now prints guidance instead of requesting thousands of pages.

```sh
python main.py --end-page 3 --output data.json
```

This requests pages 1 through 3, pausing one second between requests.
Use `--delay 3` for a longer pause. The page count and layout can change.
The parser expects a UTF-8 listing with the eleven cells described below.

**斷線後重跑同一句指令。** 新版只補指定範圍內還沒有的頁碼。
例如已有第 1、3 頁，重跑上例會只抓第 2 頁，再按頁碼存回三頁。
若第 2 頁出錯，本次會停在第 2 頁，留下之前完整存好的檔案。
Please run one writer per file. Each valid page replaces the checkpoint atomically.
A network error, an unrecognized listing or an invalid checkpoint stops the run.

A saved page number only proves that some records exist. If an older run saved
part of a page, or if the site added new listings, back up the file and use a
narrow refresh to replace that page. Older exports sometimes used the site root
for a missing link. Rechecking the affected page also repairs that value.

```sh
python main.py --start-page 2 --end-page 2 --refresh --output data.json
```

Page numbers can shift. Use a separate file for a new snapshot if you need to
compare dates. A resumed run cannot guarantee a frozen view of a changing site.

## JSON fields and tests

Each record keeps the original text for `縣市`, `學校名稱`, `年級`, `學年度`,
`領域/群科`, `科目`, `種類`, `版本` and `點閱率`. The last three fields are
`下載試卷` (question URL or null), `下載答案` (answer URL or null) and `page`
(positive listing page number).

Run `python -m unittest -v` for synthetic tests, including a missing middle
page, a failed HTTP response and a failed file replacement. No live requests
are made by these tests.

## License

This script is licensed under the MIT License. Feel free to use, modify, and distribute the script as long as you include the original license file.
