import asyncio
import os
import flet as ft
from androidtvremote2 import AndroidTVRemote
from zeroconf import ServiceBrowser, ServiceListener, Zeroconf


class TVListener(ServiceListener):
    def __init__(self, page: ft.Page, dropdown: ft.Dropdown, status_text: ft.Text):
        self.page = page
        self.dropdown = dropdown
        self.status_text = status_text
        self.tvs = {}

    def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        info = zc.get_service_info(type_, name)
        if info and info.parsed_addresses():
            ip = info.parsed_addresses()[0]
            friendly_name = name.split("._androidtvremote2")[0]
            self.tvs[ip] = friendly_name
            self.dropdown.options = [
                ft.dropdown.Option(key=k, text=f"{v} ({k})") for k, v in self.tvs.items()
            ]
            if not self.dropdown.value:
                self.dropdown.value = ip
            self.status_text.value = f"TV encontrada: {friendly_name}"
            self.page.update()

    def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass

    def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass


async def main(page: ft.Page):
    page.title = "Controle Philips TV"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = ft.Padding.symmetric(horizontal=20, vertical=24)
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    storage_dir = os.getenv("FLET_APP_STORAGE_DATA", ".")
    cert_file = os.path.join(storage_dir, "cert.pem")
    key_file = os.path.join(storage_dir, "key.pem")

    remote_holder = {"remote": None}

    status_text = ft.Text("Procurando Philips TV na rede Wi-Fi...", color=ft.Colors.BLUE_200)
    tv_dropdown = ft.Dropdown(label="Selecione a TV", expand=True)
    pin_input = ft.TextField(label="PIN exibido na TV", width=180, text_align=ft.TextAlign.CENTER)
    text_input = ft.TextField(label="Digitar texto na TV", expand=True)

    zeroconf = Zeroconf()
    listener = TVListener(page, tv_dropdown, status_text)
    ServiceBrowser(zeroconf, "_androidtvremote2._tcp.local.", listener)

    async def conectar_tv(e):
        ip = tv_dropdown.value
        if not ip:
            status_text.value = "Selecione ou aguarde encontrar uma TV."
            page.update()
            return

        status_text.value = f"Conectando a {ip}..."
        page.update()

        remote = AndroidTVRemote(
            client_name="Controle Philips App",
            certfile=cert_file,
            keyfile=key_file,
            host=ip,
        )
        await remote.async_generate_cert_if_missing()
        await remote.async_connect()
        remote_holder["remote"] = remote

        if remote.is_paired:
            status_text.value = "Conectado e pareado!"
            pin_row.visible = False
        else:
            await remote.async_start_pairing()
            status_text.value = "Digite o código PIN que apareceu na TV."
            pin_row.visible = True
        page.update()

    async def confirmar_pin(e):
        remote = remote_holder["remote"]
        if remote and pin_input.value:
            await remote.async_finish_pairing(pin_input.value.strip())
            pin_row.visible = False
            status_text.value = "TV pareada com sucesso!"
            page.update()

    async def enviar_tecla(tecla: str):
        remote = remote_holder["remote"]
        if remote:
            remote.send_key_command(tecla)

    async def abrir_app(url: str):
        remote = remote_holder["remote"]
        if remote:
            remote.send_launch_app_command(url)

    async def enviar_texto(e):
        remote = remote_holder["remote"]
        if remote and text_input.value:
            remote.send_text(text_input.value)
            text_input.value = ""
            page.update()

    pin_row = ft.Row(
        [pin_input, ft.ElevatedButton("Confirmar PIN", on_click=confirmar_pin)],
        alignment=ft.MainAxisAlignment.CENTER,
        visible=False,
    )

    def botao_controle(icone, tecla, cor=ft.Colors.ON_SURFACE):
        return ft.IconButton(
            icon=icone,
            icon_size=30,
            icon_color=cor,
            on_click=lambda _: page.run_task(enviar_tecla, tecla),
        )

    page.add(
        ft.Text("Controle Philips Android TV", size=22, weight=ft.FontWeight.BOLD),
        status_text,
        ft.Row([tv_dropdown, ft.ElevatedButton("Conectar", on_click=conectar_tv)]),
        pin_row,
        ft.Divider(height=20),
        ft.Row(
            [
                botao_controle(ft.Icons.POWER_SETTINGS_NEW, "POWER", ft.Colors.RED_400),
                botao_controle(ft.Icons.INPUT, "TV_INPUT"),
                botao_controle(ft.Icons.VOLUME_OFF, "MUTE"),
            ],
            alignment=ft.MainAxisAlignment.SPACE_EVENLY,
        ),
        ft.Container(
            padding=ft.Padding.symmetric(vertical=10),
            content=ft.Column(
                [
                    ft.Row([botao_controle(ft.Icons.KEYBOARD_ARROW_UP, "DPAD_UP")], alignment=ft.MainAxisAlignment.CENTER),
                    ft.Row(
                        [
                            botao_controle(ft.Icons.KEYBOARD_ARROW_LEFT, "DPAD_LEFT"),
                            ft.ElevatedButton("OK", on_click=lambda _: page.run_task(enviar_tecla, "DPAD_CENTER")),
                            botao_controle(ft.Icons.KEYBOARD_ARROW_RIGHT, "DPAD_RIGHT"),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                    ft.Row([botao_controle(ft.Icons.KEYBOARD_ARROW_DOWN, "DPAD_DOWN")], alignment=ft.MainAxisAlignment.CENTER),
                ]
            ),
        ),
        ft.Row(
            [
                botao_controle(ft.Icons.ARROW_BACK, "BACK"),
                botao_controle(ft.Icons.HOME, "HOME"),
                botao_controle(ft.Icons.MENU, "MENU"),
            ],
            alignment=ft.MainAxisAlignment.SPACE_EVENLY,
        ),
        ft.Row(
            [
                ft.ElevatedButton("Vol -", on_click=lambda _: page.run_task(enviar_tecla, "VOLUME_DOWN")),
                ft.ElevatedButton("Vol +", on_click=lambda _: page.run_task(enviar_tecla, "VOLUME_UP")),
                ft.ElevatedButton("Canal -", on_click=lambda _: page.run_task(enviar_tecla, "CHANNEL_DOWN")),
                ft.ElevatedButton("Canal +", on_click=lambda _: page.run_task(enviar_tecla, "CHANNEL_UP")),
            ],
            alignment=ft.MainAxisAlignment.SPACE_EVENLY,
        ),
        ft.Divider(height=15),
        ft.Row(
            [
                ft.ElevatedButton(
                    "YouTube",
                    bgcolor=ft.Colors.RED_700,
                    color=ft.Colors.WHITE,
                    on_click=lambda _: page.run_task(abrir_app, "https://youtube.com"),
                ),
                ft.ElevatedButton(
                    "Netflix",
                    bgcolor=ft.Colors.RED_900,
                    color=ft.Colors.WHITE,
                    on_click=lambda _: page.run_task(abrir_app, "https://netflix.com"),
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_EVENLY,
        ),
        ft.Row(
            [
                text_input,
                ft.IconButton(icon=ft.Icons.SEND, on_click=enviar_texto),
            ]
        ),
    )


ft.run(main)
