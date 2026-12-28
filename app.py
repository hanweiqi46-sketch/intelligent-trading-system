import warnings
import gradio as gr
from demo.ui import create_ui
from demo.util import css, js

# Gradio 6.14 读取了一个 Starlette 状态码常量，而较新版本的 Starlette 已经把它改名，
# 导致每次请求都会触发一条警告。屏蔽掉这个上游库的弃用警告，让面板控制台保持干净。
warnings.filterwarnings("ignore", message=".*HTTP_422_UNPROCESSABLE_ENTITY.*")

if __name__ == "__main__":
    ui = create_ui()
    ui.launch(
        theme=gr.themes.Default(primary_hue="sky"),
        css=css,
        js=js,
        inbrowser=True,
    )
