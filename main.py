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
            if info:
                addresses = info.parsed_addresses()
                if addresses:
                    self.on_found(name.split(".")[0], addresses[0])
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

    zc = None
    browser = None
    try:
        zc = Zeroconf()
        browser = ServiceBrowser(zc, "_androidtvremote2._tcp.local.", TVListener(on_tv_found))
    except Exception:
        status_text.value = "Digite o IP da TV manualmente."
        status_text.color = ft.Colors.AMBER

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
                try:
                    remote.disconnect()
                except Exception:
                    pass

            remote = AndroidTVRemote(
                client_name="Controle Philips Flet",
                certfile=cert_file,
                keyfile=key_file,
                host=ip,
            )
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
                status_text.value = "Tempo esgotado no pareamento. Verifique se a TV está ligada."
                status_text.color = ft.Colors.RED
            except Exception as erro:
                status_text.value = f"Falha no pareamento: {erro}"
                status_text.color = ft.Colors.RED
        except asyncio.TimeoutError:
            status_text.value = "Tempo esgotado: a TV não respondeu. Verifique o IP e o Wi-Fi."
            status_text.color = ft.Colors.RED
        except CannotConnect as erro:
            status_text.value = f"Não foi possível alcançar a TV: {erro}"
            status_text.color = ft.Colors.RED
        except Exception as erro:
            status_text.value = f"Falha ao conectar: {erro}"
            status_text.color = ft.Colors.RED
        finally:
            connect_btn.disabled = False
            page.update()

    async def confirm_pin(e):
        if not remote or not pin_input.value:
            status_text.value = "Digite o código PIN antes de confirmar."
            status_text.color = ft.Colors.RED
            page.update()
            return

        confirm_pin_btn.disabled = True
        status_text.value = "Validando PIN..."
        status_text.color = ft.Colors.AMBER
        page.update()

        try:
            pin_code = pin_input.value.strip().upper()
            await asyncio.wait_for(remote.async_finish_pairing(pin_code), timeout=10.0)
            await asyncio.wait_for(remote.async_connect(), timeout=10.0)
            status_text.value = "Pareado e conectado!"
            status_text.color = ft.Colors.GREEN
            pin_input.visible = False
            confirm_pin_btn.visible = False
            controls_container.visible = True
        except asyncio.TimeoutError:
            status_text.value = "Tempo esgotado ao confirmar o PIN."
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
            except Exception as ex:
                status_text.value = f"Erro ao enviar comando: {ex}"
                status_text.color = ft.Colors.RED
                page.update()

    def launch_app(deep_link: str):
        if remote:
            try:
                remote.send_launch_app_command(deep_link)
            except Exception as ex:
                status_text.value = f"Erro ao abrir app: {ex}"
                status_text.color = ft.Colors.RED
                page.update()

    def send_text(e):
        if remote and text_input.value:
            try:
                remote.send_text(text_input.value)
                text_input.value = ""
                page.update()
            except Exception as ex:
                status_text.value = f"Erro ao enviar texto: {ex}"
                status_text.color = ft.Colors.RED
                page.update()

    connect_btn = ft.Button(content=ft.Text("Conectar"), icon=ft.Icons.WIFI, on_click=connect_tv)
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
