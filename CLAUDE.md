# アプリ要件
- 目的: Discordから自宅にあるPCのStableDiffusionを起動して、画像生成を行う
- プラットフォーム:Discord→PC(Windows11)
- 技術: できればDiscord.py、PC側は不問
- コア機能: Discordのメッセージでプロンプトやサイズなど基本設定を取得 / そこからStable Difusionを起動、画像生成 / 生成完了
- データ: windows内のSSD
- 不要なもの:出力結果の画像の送信
- 環境: MacBook + windows11 Discord(iphone14)

# アーキテクチャ

## 全体構成

画像はDiscordに送信しない。生成画像はWindows内SSDに保存し、同一LAN上のImmichで閲覧する。

```mermaid
graph LR
    subgraph 外部
        A[iPhone / MacBook<br>Discordアプリ] --> B[Discord Cloud]
    end
    subgraph Windows11 PC
        B <-->|Gateway API| C[SDPipe Bot<br>discord.py]
        C -->|HTTP API<br>localhost:7860| D[Stable Diffusion WebUI<br>AUTOMATIC1111 --api]
        D --> C
        C -->|PNG保存| E[(SSD 出力フォルダ<br>D:\sd-output)]
        E -->|外部ライブラリとして<br>自動スキャン| F[Immich<br>Docker Desktop]
    end
    subgraph 自宅LAN
        G[MacBookブラウザ] -->|http://PCのIP:2283| F
    end
```

## コンポーネントの役割

| コンポーネント | 役割 |
|---|---|
| SDPipe Bot | Discordメッセージからプロンプト・サイズ等を解析し、生成を実行。完了時はテキストのみ返信(画像は添付しない)。`!a` / `/start` でWebUI自体の起動も行う |
| Stable Diffusion WebUI | `--api` オプション付きで起動。常駐は不要で、停止中はBot経由で起動できる。`/sdapi/v1/txt2img` で生成 |
| SSD 出力フォルダ | 生成画像(PNG)と生成パラメータ(JSON)の保存先。Immichの外部ライブラリと同一パス |
| Immich | 出力フォルダを外部ライブラリとして登録し、定期スキャンで取り込み。閲覧はLAN内ブラウザのみ(外部公開しない) |

## 処理フロー

0. (WebUIが停止中の場合) ユーザーが `!a` または `/start` を送信 → BotがWebUIプロセスを起動し、APIの応答を確認できたら「起動確認」をDiscordに返信
1. ユーザーがDiscordでコマンド送信(例: `/gen prompt:... width:512 height:768`)
2. BotがメッセージをパースしてGenerationRequestを生成、バリデーション
3. Botが「生成開始」を返信し、SD WebUI APIへtxt2imgリクエスト
4. 生成完了後、画像をSSDの出力フォルダへ保存(ファイル名: `yyyyMMdd_HHmmss_seed.png`)
5. Botが「生成完了(枚数・seed・所要時間)」をテキストで返信
6. Immichが外部ライブラリをスキャンして自動取り込み → MacBookのブラウザで閲覧

# クラス図

```mermaid
classDiagram
    class SDPipeBot {
        -config: Config
        -sd_client: SDWebUIClient
        -image_store: ImageStore
        +on_ready()
        +cmd_generate(interaction, prompt, ...)
        +cmd_status(interaction)
        +cmd_start_webui(interaction)
    }

    class WebUILauncher {
        -command: str
        +is_starting: bool
        +start() float
        -spawn()
        -wait_until_alive() float
    }

    class Config {
        +discord_token: str
        +sd_api_url: str
        +output_dir: Path
        +default_width: int
        +default_height: int
        +default_steps: int
        +load()$ Config
    }

    class PromptParser {
        +parse(raw_options) GenerationRequest
        -validate_size(width, height)
    }

    class GenerationRequest {
        +prompt: str
        +negative_prompt: str
        +width: int
        +height: int
        +steps: int
        +cfg_scale: float
        +seed: int
        +batch_size: int
        +to_payload() dict
    }

    class SDWebUIClient {
        -api_url: str
        +is_alive() bool
        +txt2img(request) list~bytes~
    }

    class ImageStore {
        -output_dir: Path
        +save(images, request) GenerationResult
        -build_filename(seed) str
        -write_metadata(request, path)
    }

    class GenerationResult {
        +saved_paths: list~Path~
        +seed: int
        +elapsed_sec: float
        +summary() str
    }

    SDPipeBot --> Config
    SDPipeBot --> PromptParser
    SDPipeBot --> SDWebUIClient
    SDPipeBot --> ImageStore
    SDPipeBot --> WebUILauncher
    WebUILauncher --> SDWebUIClient : 起動確認に使用
    PromptParser ..> GenerationRequest : 生成
    SDWebUIClient ..> GenerationRequest : 使用
    ImageStore ..> GenerationRequest : 使用
    ImageStore ..> GenerationResult : 生成
```

## クラスの責務

- **SDPipeBot**: discord.pyの`commands.Bot`を継承。スラッシュコマンドの受付と応答のみを担当し、生成処理の詳細は持たない
- **Config**: `.env`または`config.json`から設定を読み込む。トークンはコードに埋め込まない
- **PromptParser**: コマンド引数をGenerationRequestに変換。サイズ上限(VRAM保護)やstepsの範囲チェックもここで行う
- **GenerationRequest**: 生成パラメータのdataclass。WebUI APIのペイロード形式への変換を持つ
- **SDWebUIClient**: AUTOMATIC1111のREST APIラッパー。通信とbase64デコードのみ担当
- **WebUILauncher**: `!a` / `/start` でWebUIプロセス(webui-user.bat)を別コンソールで起動し、APIが応答するまでポーリングで起動確認する
- **ImageStore**: PNGの保存と、再現用パラメータJSONの書き出し。保存先はImmich外部ライブラリのパスと一致させる
- **GenerationResult**: 保存結果。Discordへの完了メッセージ文言の生成を持つ

# ディレクトリ構成(予定)

```
SDPipe/
├── CLAUDE.md
├── .env                  # DISCORD_TOKEN, SD_API_URL, OUTPUT_DIR
├── requirements.txt      # discord.py, aiohttp, python-dotenv
└── sdpipe/
    ├── __main__.py       # エントリポイント
    ├── bot.py            # SDPipeBot
    ├── config.py         # Config
    ├── parser.py         # PromptParser, GenerationRequest
    ├── sd_client.py      # SDWebUIClient
    ├── webui_launcher.py # WebUILauncher
    └── image_store.py    # ImageStore, GenerationResult
```