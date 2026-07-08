# SDPipe - Discord から Stable Diffusion を起動する Bot
#
# Windows では Git Bash 等から make を実行すること
# (make が無い場合: winget install GnuWin32.Make または scoop install make)

VENV := .venv

# venv 内の実行ファイルパスは OS で異なる
ifeq ($(OS),Windows_NT)
    PYTHON  ?= python
    VENV_BIN := $(VENV)/Scripts
else
    PYTHON  ?= python3
    VENV_BIN := $(VENV)/bin
endif

PY  := $(VENV_BIN)/python
PIP := $(VENV_BIN)/pip

.PHONY: help install run check env clean

help: ## このヘルプを表示
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

install: ## venv を作成して依存パッケージをインストール
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt

env: ## .env の雛形を作成 (既にあれば何もしない)
	@test -f .env || (cp .env.example .env && echo ".env を作成しました。DISCORD_TOKEN 等を編集してください。")
	@test -f .env && echo ".env は既に存在します。" || true

run: ## Bot を起動 (.env が必要)
	$(PY) -m sdpipe

check: ## 全モジュールの構文チェック
	$(PY) -m py_compile sdpipe/__init__.py sdpipe/__main__.py sdpipe/bot.py sdpipe/config.py sdpipe/parser.py sdpipe/sd_client.py sdpipe/image_store.py sdpipe/webui_launcher.py
	@echo "OK"

clean: ## venv とキャッシュを削除
	rm -rf $(VENV) sdpipe/__pycache__ .env.bak
