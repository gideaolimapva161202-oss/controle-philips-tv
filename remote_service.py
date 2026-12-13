"""Serviço assíncrono para comunicação com Android TV via androidtvremote2."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Callable

from androidtvremote2 import AndroidTVRemote, CannotConnect, InvalidAuth

from zeroconf import ServiceBrowser, Zeroconf


class _TvDiscoveryListener:
    def __init__(self) -> None:
        self.found_hosts: list[tuple[str, str]] = []

    def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        info = zc.get_service_info(type_, name)
        if info and info.parsed_addresses():
            ip = info.parsed_addresses()[0]
            clean_name = name.replace("._androidtvremote2._tcp.local.", "")
            self.found_hosts.append((clean_name, ip))

    def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass

    def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass


async def discover_android_tvs(timeout: float = 2.5) -> list[tuple[str, str]]:
    """Descobre TVs compatíveis com Android TV Remote V2 via mDNS."""
    zc = Zeroconf()
    listener = _TvDiscoveryListener()
    ServiceBrowser(zc, "_androidtvremote2._tcp.local.", listener)
    await asyncio.sleep(timeout)
    zc.close()
    return listener.found_hosts


def resolve_writable_storage() -> Path:
    """Garante diretório gravável no Android APK (FLET_APP_STORAGE_DATA) ou desktop."""
    base_dir = os.getenv("FLET_APP_STORAGE_DATA")
    target = Path(base_dir) if base_dir else (Path.home() / ".controle_philips")
    target.mkdir(parents=True, exist_ok=True)
    return target


class TvRemoteService:
    """Gerencia certificados TLS locais, pareamento (6467), sessão (6466) e IME nativo."""

    def __init__(
        self,
        storage_dir: Path | None = None,
        on_status_change: Callable[[str], None] | None = None,
    ) -> None:
        self.storage_dir = storage_dir or resolve_writable_storage()
        self.cert_file = str(self.storage_dir / "cert.pem")
        self.key_file = str(self.storage_dir / "key.pem")
        self.remote: AndroidTVRemote | None = None
        self.on_status_change = on_status_change

    def _emit_status(self, message: str) -> None:
        if self.on_status_change:
            self.on_status_change(message)

    async def connect(self, host: str = "192.168.1.50") -> bool:
        """Tenta conectar diretamente na porta 6466. Retorna False se precisar parear."""
        self.remote = AndroidTVRemote(
            client_name="Controle Philips Android TV",
            certfile=self.cert_file,
            keyfile=self.key_file,
            host=host,
        )
        if await self.remote.async_generate_cert_if_missing():
            self._emit_status("Certificado X.509 gerado. Iniciando pareamento (porta 6467)...")
            await self.remote.async_start_pairing()
            return False

        try:
            await self.remote.async_connect()
            self.remote.keep_reconnecting()
            self._emit_status(f"Conectado com criptografia TLS em {host}:6466")
            return True
        except InvalidAuth:
            self._emit_status("Certificado não autorizado. Exibindo PIN na TV (porta 6467)...")
            await self.remote.async_start_pairing()
            return False
        except CannotConnect as exc:
            self._emit_status(f"Falha ao alcançar {host}: {exc}")
            raise

    async def finish_pairing(self, pin_code: str) -> None:
        """Valida o PIN exibido na TV e estabelece sessão segura na porta 6466."""
        if not self.remote:
            raise RuntimeError("Instância AndroidTVRemote não inicializada.")
        await self.remote.async_finish_pairing(pin_code.strip())
        await self.remote.async_connect()
        self.remote.keep_reconnecting()
        self._emit_status(f"Pareado e conectado em {self.remote.host}:6466")

    def send_key(self, key_code: str) -> None:
        if self.remote:
            self.remote.send_key_command(key_code)

    def send_text_ime(self, text: str) -> None:
        """Envia string completa diretamente via protocolo IME sem simular tecla por tecla."""
        if self.remote and text:
            self.remote.send_text(text)

    def launch_app(self, app_link: str) -> None:
        if self.remote:
            self.remote.send_launch_app_command(app_link)

    def disconnect(self) -> None:
        if self.remote:
            self.remote.disconnect()
            self._emit_status("Sessão encerrada")
