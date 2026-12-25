"""Entry point cho MediaBatch Studio."""

from app.main_window import MediaBatchApp


def main() -> None:
    app = MediaBatchApp()
    app.mainloop()


if __name__ == "__main__":
    main()
