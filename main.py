import asyncio
import os
import flet as ft
from androidtvremote2 import AndroidTVRemote
from zeroconf import ServiceBrowser, ServiceListener, Zeroconf


class TVDiscoveryListener(ServiceListener):
    def __init__(self, on_found):
        self.on_found = on_found

    def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        info = zc.get_service_info(type_, name)
        if info and info.addresses:
            ip = ".".join(str(b) for b in info.addresses[0])
            self.on_found(name.split(".")[0], ip)

    def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass

    def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass


async def main(page: ft.Page):
    page.title = "Controle Philips TV"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 16
    page.scroll = ft.ScrollMode.AUTO

    # Diretório seguro para certificados no Android
    storage_dir = os.getenv("FLET_APP_STORAGE_DATA", ".")
    cert_file = os.path.join(storage_dir, "cert.pem")
    key_file = os.path.join(storage_dir, "key.pem")

    remote: AndroidTVRemote | None = None

    status_text = ft.Text(
        value="Desconectado",
        color=ft.Colors.RED_400,
        weight=ft.FontWeight.BOLD,
    )
    ip_input = ft.TextField(
        label="IP da TV Philips",
        hint_text="Ex: 192.168.1.50",
        expand=True,
    )
    pin_input = ft.TextField(
        label="Código PIN da TV",
        hint_text="Digite o PIN exibido na tela",
        visible=False,
    )
    text_send_input = ft.TextField(
        label="Enviar texto / pesquisa",
        expand=True,
    )

    def on_tv_found(tv_name: str, ip: str):
        if not ip_input.value:
            ip_input.value = ip
            status_text.value = f"TV encontrada: {tv_name} ({ip})"
            status_text.color = ft.Colors.AMBER_400
            page.update()

    # Busca automática via mDNS/Zeroconf
    zc = Zeroconf()
    ServiceBrowser(zc, "_androidtvremote2._tcp.local.", TVDiscoveryListener(on_tv_found))

    async def conectar_tv(e):
        nonlocal remote
        host = ip_input.value.strip()
        if not host:
            status_text.value = "Informe o IP da TV."
            status_text.color = ft.Colors.RED_400
            page.update()
            return

        status_text.value = "Conectando..."
        status_text.color = ft.Colors.BLUE_400
        page.update()

        try:
            remote = AndroidTVRemote(
                client_name="Controle Philips App",
                certfile=cert_file,
                keyfile=key_file,
                host=host,
            )
            await remote.async_generate_cert_if_missing()
            await remote.async_connect()
            status_text.value = f"Conectado a {host}"
            status_text.color = ft.Colors.GREEN_400
            pin_input.visible = False
        except Exception as err:
            if "pairing" in str(err).lower() or "cert" in str(err).lower():
                await remote.async_start_pairing()
                pin_input.visible = True
                confirm_pin_btn.visible = True
                status_text.value = "Digite o PIN mostrado na TV:"
                status_text.color = ft.Colors.AMBER_400
            else:
                status_text.value = f"Erro: {err}"
                status_text.color = ft.Colors.RED_400
        page.update()

    async def confirmar_pin(e):
        if remote and pin_input.value:
            try:
                await remote.async_finish_pairing(pin_input.value.strip())
                await remote.async_connect()
                pin_input.visible = False
                confirm_pin_btn.visible = False
                status_text.value = "Pareado e conectado!"
                status_text.color = ft.Colors.GREEN_400
            except Exception as err:
                status_text.value = f"Falha no PIN: {err}"
                status_text.color = ft.Colors.RED_400
            page.update()

    def enviar_comando(keycode: str):
        async def _send(e):
            if remote:
                remote.send_key_command(keycode)
        return _send

    def abrir_app(deep_link: str):
        async def _launch(e):
            if remote:
                remote.send_launch_app_command(deep_link)
        return _launch

    async def enviar_texto(e):
        if remote and text_send_input.value:
            remote.send_text(text_send_input.value)
            text_send_input.value = ""
            page.update()

    confirm_pin_btn = ft.Button(
        content="Confirmar PIN",
        icon=ft.Icons.CHECK,
        on_click=confirmar_pin,
        visible=False,
    )

    # Montagem da Interface (Flet 1.1.4)
    page.add(
        ft.SafeArea(
            content=ft.Column(
                spacing=14,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text("Controle Remoto Philips", size=22, weight=ft.FontWeight.BOLD),
                    status_text,
                    ft.Row(
                        controls=[
                            ip_input,
                            ft.Button(
                                content="Conectar",
                                icon=ft.Icons.WIFI,
                                on_click=conectar_tv,
                            ),
                        ]
                    ),
                    ft.Row(controls=[pin_input, confirm_pin_btn]),
                    ft.Divider(),
                    # Energia e Fonte
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                        controls=[
                            ft.Button(
                                content="Ligar/Desligar",
                                icon=ft.Icons.POWER_SETTINGS_NEW,
                                icon_color=ft.Colors.RED_400,
                                on_click=enviar_comando("POWER"),
                            ),
                            ft.Button(
                                content="HDMI / Fonte",
                                icon=ft.Icons.INPUT,
                                on_click=enviar_comando("TV_INPUT"),
                            ),
                        ],
                    ),
                    # Direcionais (D-Pad)
                    ft.Container(
                        padding=ft.Padding.symmetric(vertical=10, horizontal=10),
                        content=ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.IconButton(
                                    icon=ft.Icons.KEYBOARD_ARROW_UP,
                                    icon_size=36,
                                    on_click=enviar_comando("DPAD_UP"),
                                ),
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.CENTER,
                                    spacing=20,
                                    controls=[
                                        ft.IconButton(
                                            icon=ft.Icons.KEYBOARD_ARROW_LEFT,
                                            icon_size=36,
                                            on_click=enviar_comando("DPAD_LEFT"),
                                        ),
                                        ft.Button(
                                            content="OK",
                                            on_click=enviar_comando("DPAD_CENTER"),
                                        ),
                                        ft.IconButton(
                                            icon=ft.Icons.KEYBOARD_ARROW_RIGHT,
                                            icon_size=36,
                                            on_click=enviar_comando("DPAD_RIGHT"),
                                        ),
                                    ],
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.KEYBOARD_ARROW_DOWN,
                                    icon_size=36,
                                    on_click=enviar_comando("DPAD_DOWN"),
                                ),
                            ],
                        ),
                    ),
                    # Voltar, Home, Menu
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                        controls=[
                            ft.Button(
                                content="Voltar",
                                icon=ft.Icons.ARROW_BACK,
                                on_click=enviar_comando("BACK"),
                            ),
                            ft.Button(
                                content="Início",
                                icon=ft.Icons.HOME,
                                on_click=enviar_comando("HOME"),
                            ),
                            ft.Button(
                                content="Menu",
                                icon=ft.Icons.MENU,
                                on_click=enviar_comando("MENU"),
                            ),
                        ],
                    ),
                    # Volume e Canais
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                        controls=[
                            ft.Column(
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Button(content="Vol +", on_click=enviar_comando("VOLUME_UP")),
                                    ft.Button(content="Mudo", on_click=enviar_comando("VOLUME_MUTE")),
                                    ft.Button(content="Vol -", on_click=enviar_comando("VOLUME_DOWN")),
