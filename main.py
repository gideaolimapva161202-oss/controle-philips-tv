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
        info = zc.get_service_info(type_, name)
        if info:
            addresses = info.parsed_addresses()
            if addresses:
                self.on_found(name.split(".")[0], addresses[0])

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

    zc = Zeroconf()
    ServiceBrowser(zc, "_androidtvremote2._tcp.local.", TVListener(on_tv_found))

    async def connect_tv(e):
        nonlocal remote
        host = (ip_input.value or "").strip()
        if not host:
            status_text.value = "Informe o IP da TV."
            status_text.color = ft.Colors.RED
            page.update()
            return

        status_text.value = f"Conectando a {host}..."
        status_text.color = ft.Colors.AMBER
        page.update()

        try:
            remote = AndroidTVRemote(
                client_name="Controle Philips Flet",
                certfile=cert_file,
                keyfile=key_file,
                host=host,
            )
            if await remote.async_generate_cert_if_missing():
                status_text.value = "Certificado gerado. Iniciando pareamento..."
                page.update()

            await remote.async_connect()
            status_text.value = "Conectado com sucesso!"
            status_text.color = ft.Colors.GREEN
            pin_input.visible = False
            confirm_pin_btn.visible = False
            controls_container.visible = True
            page.update()

        except InvalidAuth:
            status_text.value = "Pareamento necessário. Digite o PIN mostrado na TV."
            status_text.color = ft.Colors.ORANGE
            await remote.async_start_pairing()
            pin_input.visible = True
            confirm_pin_btn.visible = True
            page.update()

        except (CannotConnect, Exception) as ex:
            status_text.value = f"Erro ao conectar: {ex}"
            status_text.color = ft.Colors.RED
            page.update()

    async def confirm_pin(e):
        if not remote or not pin_input.value:
            return
        try:
            await remote.async_finish_pairing(pin_input.value.strip())
            await remote.async_connect()
            status_text.value = "Pareado e conectado!"
            status_text.color = ft.Colors.GREEN
            pin_input.visible = False
            confirm_pin_btn.visible = False
            controls_container.visible = True
            page.update()
        except Exception as ex:
            status_text.value = f"PIN inválido ou erro: {ex}"
            status_text.color = ft.Colors.RED
            page.update()

    def send_key(key_code: str):
        if remote:
            try:
                remote.send_key_command(key_code)
            except ConnectionClosed:
                status_text.value = "Conexão perdida. Conecte novamente."
                status_text.color = ft.Colors.RED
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

    connect_btn = ft.Button(
        content=ft.Text("Conectar"),
        icon=ft.Icons.WIFI,
        on_click=connect_tv,
    )
    confirm_pin_btn = ft.Button(
        content=ft.Text("Confirmar PIN"),
        icon=ft.Icons.CHECK,
        on_click=confirm_pin,
        visible=False,
    )
    text_input = ft.TextField(label="Enviar texto para a TV", expand=True, on_submit=send_text)
    send_text_btn = ft.IconButton(icon=ft.Icons.SEND, on_click=send_text)

    controls_container = ft.Column(
        visible=False,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=15,
        controls=[
            ft.Divider(),
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                controls=[
                    ft.IconButton(
                        icon=ft.Icons.POWER_SETTINGS_NEW,
                        icon_color=ft.Colors.RED,
                        icon_size=32,
                        on_click=lambda _: send_key("POWER"),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.HOME,
                        icon_size=32,
                        on_click=lambda _: send_key("HOME"),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.ARROW_BACK,
                        icon_size=32,
                        on_click=lambda _: send_key("BACK"),
                    ),
                ],
            ),
            ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=5,
                controls=[
                    ft.IconButton(
                        icon=ft.Icons.KEYBOARD_ARROW_UP,
                        icon_size=40,
                        on_click=lambda _: send_key("DPAD_UP"),
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=20,
                        controls=[
                            ft.IconButton(
                                icon=ft.Icons.KEYBOARD_ARROW_LEFT,
                                icon_size=40,
                                on_click=lambda _: send_key("DPAD_LEFT"),
                            ),
                            ft.Button(
                                content=ft.Text("OK"),
                                on_click=lambda _: send_key("DPAD_CENTER"),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.KEYBOARD_ARROW_RIGHT,
                                icon_size=40,
                                on_click=lambda _: send_key("DPAD_RIGHT"),
                            ),
                        ],
                    ),
                    ft.IconButton(
                        icon=ft.Icons.KEYBOARD_ARROW_DOWN,
                        icon_size=40,
                        on_click=lambda _: send_key("DPAD_DOWN"),
                    ),
                ],
            ),
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                controls=[
                    ft.Column(
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text("Volume"),
                            ft.IconButton(
                                icon=ft.Icons.VOLUME_UP,
                                on_click=lambda _: send_key("VOLUME_UP"),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.VOLUME_MUTE,
                                on_click=lambda _: send_key("VOLUME_MUTE"),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.VOLUME_DOWN,
                                on_click=lambda _: send_key("VOLUME_DOWN"),
                            ),
                        ],
                    ),
                    ft.Column(
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text("Canais"),
                            ft.IconButton(
                                icon=ft.Icons.ADD,
                                on_click=lambda _: send_key("CHANNEL_UP"),
                            ),
                            ft.Text("CH"),
                            ft.IconButton(
