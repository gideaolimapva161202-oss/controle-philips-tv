import asyncio
import os
from pathlib import Path
import flet as ft
from androidtvremote2 import AndroidTVRemote, CannotConnect, ConnectionClosed, InvalidAuth
from zeroconf import ServiceBrowser, ServiceListener, Zeroconf


class TVListener(ServiceListener):
    def __init__(self, on_found):
        self.on_found = on_found

    def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        try:
            info = zc.get_service_info(type_, name)
            if info and info.parsed_addresses():
                self.on_found(name.split(".")[0], info.parsed_addresses()[0])
        except Exception:
            pass

    def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass

    def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass


async def main(page: ft.Page):
    page.title = "Controle Philips TV"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 20
    page.scroll = ft.ScrollMode.AUTO

    storage_dir = Path(os.getenv("FLET_APP_STORAGE_DATA", "."))
    storage_dir.mkdir(parents=True, exist_ok=True)
    cert_file = str(storage_dir / "cert.pem")
    key_file = str(storage_dir / "key.pem")

    remote: AndroidTVRemote | None = None
    discovered_tvs: dict[str, str] = {}
    loop = asyncio.get_running_loop()

    status_text = ft.Text("Procurando TVs na rede Wi-Fi...", color=ft.Colors.AMBER)
    tv_dropdown = ft.Dropdown(label="Selecione a TV ou digite o IP", expand=True, options=[])
    ip_input = ft.TextField(label="IP da TV (ex: 192.168.1.50)", expand=True)
    pin_input = ft.TextField(
        label="Código PIN exibido na TV",
        visible=False,
        keyboard_type=ft.KeyboardType.TEXT,
        capitalization=ft.TextCapitalization.CHARACTERS,
    )

    def update_ui_tv_found(name: str, ip: str):
        if ip not in discovered_tvs.values():
            discovered_tvs[name] = ip
            tv_dropdown.options.append(ft.dropdown.Option(key=ip, text=f"{name} ({ip})"))
            if not ip_input.value:
                ip_input.value = ip
            status_text.value = f"TV encontrada: {name} ({ip})"
            status_text.color = ft.Colors.GREEN
            page.update()

    def on_tv_found(name: str, ip: str):
        loop.call_soon_threadsafe(update_ui_tv_found, name, ip)

    def on_dropdown_change(e):
        if tv_dropdown.value:
            ip_input.value = tv_dropdown.value
            page.update()

    tv_dropdown.on_change = on_dropdown_change

    zc, browser = None, None
    try:
        zc = Zeroconf()
        browser = ServiceBrowser(zc, "_androidtvremote2._tcp.local.", TVListener(on_tv_found))
    except Exception:
        status_text.value = "Digite o IP da TV manualmente."

    async def on_disconnect(e):
        try:
            if browser:
                browser.cancel()
            if zc:
                zc.close()
            if remote:
                remote.disconnect()
        except Exception:
            pass

    page.on_disconnect = on_disconnect
    async def connect_tv(e):
        nonlocal remote
        ip = (ip_input.value or "").strip()
        if not ip:
            status_text.value = "Digite ou selecione o IP da TV."
            status_text.color = ft.Colors.RED
            page.update()
            return

        connect_btn.disabled = True
        status_text.value = "Conectando à TV..."
        status_text.color = ft.Colors.AMBER
        page.update()

        try:
            if remote:
                remote.disconnect()
            remote = AndroidTVRemote(client_name="Controle Philips Flet", certfile=cert_file, keyfile=key_file, host=ip)
            await remote.async_generate_cert_if_missing()
            await asyncio.wait_for(remote.async_connect(), timeout=10.0)
            status_text.value = "Conectado com sucesso!"
            status_text.color = ft.Colors.GREEN
            pin_input.visible = False
            confirm_pin_btn.visible = False
            controls_container.visible = True
        except InvalidAuth:
            try:
                await asyncio.wait_for(remote.async_start_pairing(), timeout=10.0)
                status_text.value = "Digite o PIN exibido na TV!"
                status_text.color = ft.Colors.ORANGE
                pin_input.visible = True
                confirm_pin_btn.visible = True
            except asyncio.TimeoutError:
                status_text.value = "Tempo esgotado: a TV não respondeu. Verifique se ela está ligada."
                status_text.color = ft.Colors.RED
            except Exception as erro:
                status_text.value = f"Falha ao conectar: {erro}"
                status_text.color = ft.Colors.RED
        except asyncio.TimeoutError:
            status_text.value = "Tempo esgotado: a TV não respondeu. Verifique se ela está ligada."
            status_text.color = ft.Colors.RED
        except CannotConnect as erro:
            status_text.value = f"Falha ao conectar: {erro}"
            status_text.color = ft.Colors.RED
        except Exception as erro:
            status_text.value = f"Falha ao conectar: {erro}"
            status_text.color = ft.Colors.RED
        finally:
            connect_btn.disabled = False
            page.update()

    async def confirm_pin(e):
        if not remote or not pin_input.value:
            return
        confirm_pin_btn.disabled = True
        status_text.value = "Validando PIN..."
        page.update()
        try:
            await asyncio.wait_for(remote.async_finish_pairing(pin_input.value.strip().upper()), timeout=10.0)
            await asyncio.wait_for(remote.async_connect(), timeout=10.0)
            status_text.value = "Pareado e conectado!"
            status_text.color = ft.Colors.GREEN
            pin_input.visible = False
            confirm_pin_btn.visible = False
            controls_container.visible = True
        except asyncio.TimeoutError:
            status_text.value = "Tempo esgotado ao confirmar PIN."
            status_text.color = ft.Colors.RED
        except Exception as ex:
            status_text.value = f"PIN inválido ou erro: {ex}"
            status_text.color = ft.Colors.RED
        finally:
            confirm_pin_btn.disabled = False
            page.update()

    def send_key(key_code: str):
        if remote:
            try:
                remote.send_key_command(key_code)
            except ConnectionClosed:
                status_text.value = "Conexão perdida. Conecte novamente."
                status_text.color = ft.Colors.RED
                controls_container.visible = False
                page.update()

    def launch_app(deep_link: str):
        if remote:
            try:
                remote.send_launch_app_command(deep_link)
            except Exception as ex:
                status_text.value = f"Erro ao abrir app: {ex}"
                page.update()

    def send_text(e):
        if remote and text_input.value:
            remote.send_text(text_input.value)
            text_input.value = ""
            page.update()

    connect_btn = ft.Button(content=ft.Text("Conectar"), icon=ft.Icons.WIFI, on_click=connect_tv)
    confirm_pin_btn = ft.Button(content=ft.Text("Confirmar PIN"), icon=ft.Icons.CHECK, on_click=confirm_pin, visible=False)
    text_input = ft.TextField(label="Enviar texto para a TV", expand=True, on_submit=send_text)
    send_text_btn = ft.IconButton(icon=ft.Icons.SEND, on_click=send_text)

    top_row = ft.Row(
        alignment=ft.MainAxisAlignment.SPACE_EVENLY,
        controls=[
            ft.IconButton(icon=ft.Icons.POWER_SETTINGS_NEW, icon_color=ft.Colors.RED, icon_size=32, on_click=lambda _: send_key("POWER")),
            ft.IconButton(icon=ft.Icons.HOME, icon_size=32, on_click=lambda _: send_key("HOME")),
            ft.IconButton(icon=ft.Icons.ARROW_BACK, icon_size=32, on_click=lambda _: send_key("BACK")),
        ],
    )

    dpad_mid_row = ft.Row(
        alignment=ft.MainAxisAlignment.CENTER,
        spacing=20,
        controls=[
            ft.IconButton(icon=ft.Icons.KEYBOARD_ARROW_LEFT, icon_size=40, on_click=lambda _: send_key("DPAD_LEFT")),
            ft.Button(content=ft.Text("OK"), on_click=lambda _: send_key("DPAD_CENTER")),
            ft.IconButton(icon=ft.Icons.KEYBOARD_ARROW_RIGHT, icon_size=40, on_click=lambda _: send_key("DPAD_RIGHT")),
        ],
    )

    dpad_col = ft.Column(
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=5,
        controls=[
            ft.IconButton(icon=ft.Icons.KEYBOARD_ARROW_UP, icon_size=40, on_click=lambda _: send_key("DPAD_UP")),
            dpad_mid_row,
            ft.IconButton(icon=ft.Icons.KEYBOARD_ARROW_DOWN, icon_size=40, on_click=lambda _: send_key("DPAD_DOWN")),
        ],
    )

    vol_col = ft.Column(
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.Text("Volume"),
            ft.IconButton(icon=ft.Icons.VOLUME_UP, on_click=lambda _: send_key("VOLUME_UP")),
            ft.IconButton(icon=ft.Icons.VOLUME_MUTE, on_click=lambda _: send_key("VOLUME_MUTE")),
            ft.IconButton(icon=ft.Icons.VOLUME_DOWN, on_click=lambda _: send_key("VOLUME_DOWN")),
        ],
    )

    ch_col = ft.Column(
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.Text("Canais"),
            ft.IconButton(icon=ft.Icons.ADD, on_click=lambda _: send_key("CHANNEL_UP")),
            ft.Text("CH"),
            ft.IconButton(icon=ft.Icons.REMOVE, on_click=lambda _: send_key("CHANNEL_DOWN")),
        ],
    )

    vol_ch_row = ft.Row(alignment=ft.MainAxisAlignment.SPACE_EVENLY, controls=[vol_col, ch_col])
    text_row = ft.Row(controls=[text_input, send_text_btn])
    apps_row = ft.Row(
        alignment=ft.MainAxisAlignment.SPACE_EVENLY,
        controls=[
            ft.OutlinedButton(content=ft.Text("YouTube"), on_click=lambda _: launch_app("https://youtube.com")),
            ft.OutlinedButton(content=ft.Text("Netflix"), on_click=lambda _: launch_app("https://netflix.com")),
        ],
    )

    controls_container = ft.Column(
        visible=False,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=15,
        controls=[ft.Divider(), top_row, dpad_col, vol_ch_row, text_row, apps_row],
    )

    page.add(
        status_text,
        ft.Row(controls=[tv_dropdown]),
        ft.Row(controls=[ip_input, connect_btn]),
        ft.Row(controls=[pin_input, confirm_pin_btn]),
        controls_container,
    )


if __name__ == "__main__":
    ft.run(main)
