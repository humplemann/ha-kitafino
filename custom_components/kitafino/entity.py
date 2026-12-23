"""Base entity for kitafino."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import KitafinoChild
from .const import DOMAIN, PORTAL_URL
from .coordinator import KitafinoCoordinator


class KitafinoEntity(CoordinatorEntity[KitafinoCoordinator]):
    """An entity that belongs to one child account."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: KitafinoCoordinator, child: KitafinoChild, key: str
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._child_id = child.id
        self._attr_unique_id = f"{child.id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, child.id)},
            name=child.name,
            manufacturer="kitafino",
            model=child.facility,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=PORTAL_URL,
        )

    @property
    def child(self) -> KitafinoChild | None:
        """Return the current data of the child."""
        return self.coordinator.data.get(self._child_id)

    @property
    def available(self) -> bool:
        """Return True if the child is still part of the account."""
        return super().available and self.child is not None
