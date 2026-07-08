"""エントリポイント: python -m sdpipe で起動する。"""
import logging
import sys

from sdpipe.bot import SDPipeBot
from sdpipe.config import Config


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        config = Config.load()
    except RuntimeError as e:
        print(f"設定エラー: {e}", file=sys.stderr)
        sys.exit(1)

    bot = SDPipeBot(config)
    bot.run(config.discord_token, log_handler=None)


if __name__ == "__main__":
    main()
