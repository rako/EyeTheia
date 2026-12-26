import tkinter as tk
from tkinter import ttk

from utils.OverlaySettings import load_opacity, save_opacity


def main():
    root = tk.Tk()
    root.title("EyeTheia - Opacity")
    root.geometry("380x150")
    root.resizable(False, False)
    root.attributes("-topmost", True)

    value = tk.IntVar(
        value=round(load_opacity() * 100)
    )

    label = ttk.Label(
        root,
        text=f"Opacity: {value.get()}%",
        font=("Segoe UI", 12),
    )
    label.pack(pady=(15, 5))

    def update(position):
        percent = round(float(position))
        label.config(text=f"Opacity: {percent}%")
        save_opacity(percent / 100)

    slider = tk.Scale(
        root,
        from_=0,
        to=100,
        orient=tk.HORIZONTAL,
        variable=value,
        command=update,
        showvalue=False,
        length=320,
    )
    slider.pack(pady=5)

    ttk.Button(
        root,
        text="Close",
        command=root.destroy,
    ).pack(pady=8)

    root.mainloop()


if __name__ == "__main__":
    main()
