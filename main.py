"""启动入口：python main.py 后会自动打开浏览器。"""
import socket
import threading
import webbrowser

import uvicorn


def lan_ip() -> str:
    """获取本机在局域网中的 IP，失败则回退到本机地址。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


if __name__ == "__main__":
    ip = lan_ip()
    print("L · AI 恋人 已启动")
    print(f"  电脑访问：http://127.0.0.1:8000")
    print(f"  手机访问（需同一 Wi-Fi）：http://{ip}:8000")
    print("按 Ctrl + C 结束程序。")
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:8000")).start()
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, log_level="info")

