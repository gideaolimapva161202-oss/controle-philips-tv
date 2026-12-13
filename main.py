"""Aplicativo mobile Controle Philips Android TV em Python + Flet + androidtvremote2.
Auditado para Android APK: BoxConstraints responsivo, storage gravável, mDNS não-bloqueante,
Touchpad de gestos, Teclado Numérico e envio direto via IME."""

from __future__ import annotations

import flet as ft

from remote_service import TvRemoteService, discover_android_tvs


async def main(page: ft.Page) -> None:
    page.title = "Controle Philips Android TV"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#0B0E14"
    page.padding = ft.padding.symmetric(horizontal=14, vertical=18)
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
    page.scroll = ft.ScrollMode.AUTO

    saved_ip = await page.client_storage.get_async("tv_host")
    initial_ip = saved_ip if isinstance(saved_ip, str) and saved_ip.strip() else "192.168.1.50"

    status_text = ft.Text("Desconectado · Porta 6466/6467", size=12, color="#94A3B8")
    tv_state_text = ft.Text("Aguardando conexão", size=11, color="#64748B")
    gesture_hint = ft.Text("Deslize para navegar · Toque para OK", size=11, color="#64748B")

    host_input = ft.TextField(
        label="IP da TV (rede Wi-Fi local)",
        value=initial_ip,
        border_color="#1E293B",
        focused_border_color="#38BDF8",
        dense=True,
        expand=True,
    )
    pin_input = ft.TextField(
        label="PIN exibido na TV (6 dígitos)",
        hint_text="Ex: 4A9F2C",
        max_length=6,
        capitalization=ft.TextCapitalization.CHARACTERS,
        autofocus=True,
    )
    pin_error_text = ft.Text("", size=12, color="#F87171", visible=False)
    haptics = ft.HapticFeedback()
    page.overlay.append(haptics)

    def update_status(msg: str) -> None:
        status_text.value = msg
        page.update()

    def update_tv_state(state: dict) -> None:
        parts: list[str] = []
        if state.get("is_on") is True:
            parts.append("TV Ligada")
        elif state.get("is_on") is False:
            parts.append("Standby")
        if state.get("current_app"):
            parts.append(str(state["current_app"]))
        vol = state.get("volume_info") or {}
        if isinstance(vol, dict) and "level" in vol:
            parts.append(f"Vol {vol['level']}")
        tv_state_text.value = " · ".join(parts) if parts else "Sessão ativa"
        page.update()

    service = TvRemoteService(
        on_status_change=update_status,
        on_tv_state_change=update_tv_state,
    )

    def trigger_haptic() -> None:
        try:
            haptics.light_impact()
        except Exception:
            pass

    def send_key(key: str, direction: str = "SHORT") -> None:
        trigger_haptic()
        service.send_key(key, direction)

    def send_app(link: str) -> None:
        trigger_haptic()
        service.launch_app(link)

    async def confirm_pairing(_: ft.ControlEvent) -> None:
        pin_error_text.visible = False
        if not pin_input.value or not pin_input.value.strip():
            pin_error_text.value = "Digite o código exibido na tela da TV."
            pin_error_text.visible = True
            page.update()
            return
        try:
            await service.finish_pairing(pin_input.value)
            pairing_dialog.open = False
            pin_input.value = ""
        except Exception as exc:
            pin_error_text.value = f"Falha ao validar PIN: {exc}"
            pin_error_text.visible = True
        page.update()

    def close_pairing_dialog(_: ft.ControlEvent) -> None:
        pairing_dialog.open = False
        pin_error_text.visible = False
        page.update()

    pairing_dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Pareamento Android TV V2"),
        content=ft.Column(
            tight=True,
            spacing=10,
            controls=[
                ft.Text(
                    "Digite o código hexadecimal exibido na tela da sua TV (porta 6467).",
                    size=13,
                    color="#CBD5E1",
                ),
                pin_input,
                pin_error_text,
            ],
        ),
        actions=[
            ft.TextButton("Cancelar", on_click=close_pairing_dialog),
            ft.FilledButton("Validar PIN", on_click=lambda e: page.run_task(confirm_pairing, e)),
        ],
    )
    page.overlay.append(pairing_dialog)

    async def handle_connect(_: ft.ControlEvent | None = None) -> None:
        target_ip = (host_input.value or "").strip()
        if not target_ip:
            update_status("Informe o IP da TV antes de conectar.")
            return

        await page.client_storage.set_async("tv_host", target_ip)
        update_status("Conectando via TLS...")
        try:
            paired = await service.connect(target_ip)
            if not paired:
                pin_error_text.visible = False
                pairing_dialog.open = True
                page.update()
        except Exception as exc:
            update_status(f"Não foi possível conectar em {target_ip}: {exc}")

    async def handle_scan(_: ft.ControlEvent) -> None:
        update_status("Buscando TVs via mDNS (_androidtvremote2._tcp.local.)...")
        try:
            devices = await discover_android_tvs()
            if devices:
                name, ip = devices[0]
                host_input.value = ip
                await page.client_storage.set_async("tv_host", ip)
                update_status(f"Encontrada: {name} ({ip})")
            else:
                update_status("Nenhuma Android TV encontrada no Wi-Fi local")
        except Exception as exc:
            update_status(f"Erro na busca mDNS: {exc}")
        page.update()


    def submit_ime_text(text_value: str | None) -> None:
        clean = (text_value or "").strip()
        if not clean:
            return
        trigger_haptic()
        if service.send_text_ime(clean):
            keyboard_input.value = ""
            update_status(f"Texto enviado via IME: '{clean}'")

    keyboard_input = ft.TextField(
        hint_text="Digitar direto na TV (IME nativo)...",
        dense=True,
        expand=True,
        on_submit=lambda e: submit_ime_text(e.control.value),
    )

    def key_btn(icon: str, key_code: str, tooltip: str, size: int = 56) -> ft.Container:
        return ft.Container(
            width=size,
            height=size,
            border_radius=size // 2,
            bgcolor="#161C28",
            border=ft.border.all(1, "#273244"),
            alignment=ft.alignment.center,
            tooltip=tooltip,
            ink=True,
            on_click=lambda _: send_key(key_code),
            content=ft.Icon(icon, color="#F8FAFC", size=22),
        )

    def digit_btn(digit: str) -> ft.Container:
        return ft.Container(
            width=68,
            height=46,
            border_radius=12,
            bgcolor="#161C28",
            border=ft.border.all(1, "#273244"),
            alignment=ft.alignment.center,
            ink=True,
            on_click=lambda _: send_key(f"KEYCODE_{digit}"),
            content=ft.Text(digit, size=16, weight=ft.FontWeight.W_600, color="#F8FAFC"),
        )

    # 1. D-Pad Físico Clássico
    dpad_view = ft.Column(
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=10,
        controls=[
            key_btn(ft.Icons.KEYBOARD_ARROW_UP, "DPAD_UP", "Cima"),
            ft.Row(
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=10,
                controls=[
                    key_btn(ft.Icons.KEYBOARD_ARROW_LEFT, "DPAD_LEFT", "Esquerda"),
                    ft.Container(
                        width=64,
                        height=64,
                        border_radius=32,
                        bgcolor="#38BDF8",
                        alignment=ft.alignment.center,
                        ink=True,
                        on_click=lambda _: send_key("DPAD_CENTER"),
                        content=ft.Text("OK", weight=ft.FontWeight.BOLD, color="#0B0E14", size=16),
                    ),
                    key_btn(ft.Icons.KEYBOARD_ARROW_RIGHT, "DPAD_RIGHT", "Direita"),
                ],
            ),
            key_btn(ft.Icons.KEYBOARD_ARROW_DOWN, "DPAD_DOWN", "Baixo"),
        ],
    )

    # 2. Touchpad de Gestos (Swipe + Tap)
    pan_delta = {"dx": 0.0, "dy": 0.0}

    def on_pad_update(e: ft.DragUpdateEvent) -> None:
        pan_delta["dx"] += e.delta_x
        pan_delta["dy"] += e.delta_y

    def on_pad_end(_: ft.DragEndEvent) -> None:
        dx, dy = pan_delta["dx"], pan_delta["dy"]
        pan_delta["dx"], pan_delta["dy"] = 0.0, 0.0
        if abs(dx) < 18 and abs(dy) < 18:
            return
        if abs(dx) > abs(dy):
            key = "DPAD_RIGHT" if dx > 0 else "DPAD_LEFT"
            gesture_hint.value = "Swipe Direita" if dx > 0 else "Swipe Esquerda"
        else:
            key = "DPAD_DOWN" if dy > 0 else "DPAD_UP"
            gesture_hint.value = "Swipe Baixo" if dy > 0 else "Swipe Cima"
        send_key(key)
        page.update()

    touchpad_view = ft.GestureDetector(
        on_pan_update=on_pad_update,
        on_pan_end=on_pad_end,
        on_tap=lambda _: send_key("DPAD_CENTER"),
        content=ft.Container(
            width=260,
            height=196,
            border_radius=22,
            bgcolor="#131924",
            border=ft.border.all(1, "#2A364B"),
            alignment=ft.alignment.center,
            content=ft.Column(
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=6,
                controls=[
                    ft.Icon(ft.Icons.TOUCH_APP_OUTLINED, color="#38BDF8", size=30),
                    gesture_hint,
                ],
            ),
        ),
    )

    # 3. Teclado Numérico (0-9) + Info + Entrada HDMI
    numpad_view = ft.Column(
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=8,
        controls=[
            ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=8, controls=[digit_btn("1"), digit_btn("2"), digit_btn("3")]),
            ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=8, controls=[digit_btn("4"), digit_btn("5"), digit_btn("6")]),
            ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=8, controls=[digit_btn("7"), digit_btn("8"), digit_btn("9")]),
            ft.Row(
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=8,
                controls=[
                    key_btn(ft.Icons.INFO_OUTLINE, "INFO", "Info", 46),
                    digit_btn("0"),
                    key_btn(ft.Icons.INPUT, "TV_INPUT", "Entrada HDMI", 46),
                ],
            ),
        ],
    )

    control_surface = ft.Container(content=dpad_view, padding=ft.padding.symmetric(vertical=6))

    def switch_mode(mode: str) -> None:
        if mode == "dpad":
            control_surface.content = dpad_view
        elif mode == "touchpad":
            control_surface.content = touchpad_view
        else:
            control_surface.content = numpad_view
        page.update()

    mode_selector = ft.SegmentedButton(
        selected={"dpad"},
        on_change=lambda e: switch_mode(next(iter(e.control.selected))),
        segments=[
            ft.Segment(value="dpad", label=ft.Text("D-Pad", size=12)),
            ft.Segment(value="touchpad", label=ft.Text("Touchpad", size=12)),
            ft.Segment(value="numpad", label=ft.Text("Numérico", size=12)),
        ],
    )

    app_shortcuts = ft.Row(
        wrap=True,
        spacing=8,
        run_spacing=8,
        alignment=ft.MainAxisAlignment.CENTER,
        controls=[
            ft.FilledTonalButton(
                "YouTube",
                on_click=lambda _: send_app("https://www.youtube.com"),
            ),
            ft.FilledTonalButton(
                "Netflix",
                on_click=lambda _: send_app("netflix://"),
            ),
            ft.FilledTonalButton(
                "Prime Video",
                on_click=lambda _: send_app("https://app.primevideo.com"),
            ),
            ft.FilledTonalButton(
                "Globoplay",
                on_click=lambda _: send_app("https://globoplay.globo.com"),
            ),
        ],
    )

    page.add(
        ft.Container(
            constraints=ft.BoxConstraints(max_width=400),
            bgcolor="#11151E",
            border=ft.border.all(1, "#1E293B"),
            border_radius=28,
            padding=18,
            content=ft.Column(
                spacing=14,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=2,
                                controls=[
                                    ft.Text("Controle Philips Android TV", size=16, weight=ft.FontWeight.BOLD),
                                    tv_state_text,
                                ],
                            ),
                            ft.IconButton(
                                ft.Icons.POWER_SETTINGS_NEW,
                                icon_color="#EF4444",
                                tooltip="Ligar / Suspender",
                                on_click=lambda _: send_key("POWER"),
                            ),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            host_input,
                            ft.IconButton(ft.Icons.WIFI_FIND, tooltip="Buscar mDNS", on_click=lambda e: page.run_task(handle_scan, e)),
                            ft.FilledButton("Conectar", on_click=lambda e: page.run_task(handle_connect, e)),
                        ],
                    ),
                    status_text,
                    ft.Divider(height=1, color="#1E293B"),
                    mode_selector,
                    control_surface,
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                        controls=[
                            key_btn(ft.Icons.ARROW_BACK, "BACK", "Voltar", 48),
                            key_btn(ft.Icons.HOME_OUTLINED, "HOME", "Início", 48),
                            key_btn(ft.Icons.MIC_NONE, "ASSIST", "Assistente", 48),
                        ],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Row(
                                spacing=6,
                                controls=[
                                    key_btn(ft.Icons.VOLUME_DOWN, "VOLUME_DOWN", "Vol -", 44),
                                    key_btn(ft.Icons.VOLUME_OFF, "MUTE", "Mudo", 44),
                                    key_btn(ft.Icons.VOLUME_UP, "VOLUME_UP", "Vol +", 44),
                                ],
                            ),
                            ft.Row(
                                spacing=6,
                                controls=[
                                    key_btn(ft.Icons.KEYBOARD_ARROW_DOWN, "CHANNEL_DOWN", "CH -", 44),
                                    key_btn(ft.Icons.KEYBOARD_ARROW_UP, "CHANNEL_UP", "CH +", 44),
                                ],
                            ),
                        ],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                        controls=[
                            key_btn(ft.Icons.SKIP_PREVIOUS, "MEDIA_PREVIOUS", "Anterior", 42),
                            key_btn(ft.Icons.FAST_REWIND, "MEDIA_REWIND", "Retroceder", 42),
                            key_btn(ft.Icons.PLAY_ARROW, "MEDIA_PLAY_PAUSE", "Play/Pause", 48),
                            key_btn(ft.Icons.FAST_FORWARD, "MEDIA_FAST_FORWARD", "Avançar", 42),
                            key_btn(ft.Icons.SKIP_NEXT, "MEDIA_NEXT", "Próximo", 42),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            keyboard_input,
                            ft.IconButton(
                                ft.Icons.SEND,
                                tooltip="Enviar via IME nativo",
                                on_click=lambda _: submit_ime_text(keyboard_input.value),
                            ),
                        ],
                    ),
                    app_shortcuts,
                ],
            ),
        )
    )


ft.app(target=main)
