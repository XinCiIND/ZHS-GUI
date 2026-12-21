"""程序入口"""

from zhs_gui.app import App
from zhs_gui.common import tk


def main() -> None:

    root = tk.Tk()

    App(root)

    root.mainloop()


__all__ = [
    "App",
    "main",
    "tk",
]

if __name__ == "__main__":
    main()
