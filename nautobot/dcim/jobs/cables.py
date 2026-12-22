from nautobot.dcim.models import Cable, Device
from nautobot.extras.jobs import Job
from nautobot.extras.models import Status

name = "System Jobs"

DECOMMISSIONING_STATUS_NAME = "Decommissioning"


class MarkDecommissioningCables(Job):
    """
    Mark cables as Decommissioning when the devices at both of their ends have a Decommissioning status.
    """

    class Meta:
        name = "Mark Cables of Decommissioning Devices as Decommissioning"
        description = (
            "Set the status of each cable to Decommissioning when every device connected at both ends "
            "of the cable has a Decommissioning status."
        )
        has_sensitive_variables = False

    def run(self):  # pylint: disable=arguments-differ
        try:
            cable_status = Status.objects.get_for_model(Cable).get(name=DECOMMISSIONING_STATUS_NAME)
        except Status.DoesNotExist:
            self.fail("Cable status '%s' does not exist", DECOMMISSIONING_STATUS_NAME)
            return

        decommissioning_device_ids = set(
            Device.objects.filter(status__name=DECOMMISSIONING_STATUS_NAME).values_list("pk", flat=True)
        )
        if not decommissioning_device_ids:
            self.logger.info("No devices have a Decommissioning status, nothing to do.")
            return

        cables = Cable.objects.restrict(self.user, "change").exclude(status=cable_status)

        updated_count = 0
        for cable in cables:
            # Collect the IDs of the devices terminating on each side of the cable.
            # Non-device terminations (e.g. circuit terminations) have no `device_id` and are ignored.
            device_ids = {"A": set(), "B": set()}
            for endpoint in cable.terminations.all():
                device_id = getattr(endpoint.termination, "device_id", None)
                if device_id is not None:
                    device_ids[endpoint.cable_end].add(device_id)

            # Both ends must be connected to at least one device, and every such device must be decommissioning.
            if not device_ids["A"] or not device_ids["B"]:
                continue
            if not (device_ids["A"] | device_ids["B"]) <= decommissioning_device_ids:
                continue

            cable.status = cable_status
            cable.save()
            updated_count += 1
            self.logger.info("Marked cable as %s", DECOMMISSIONING_STATUS_NAME, extra={"object": cable})

        self.logger.info("%d cable(s) marked as %s", updated_count, DECOMMISSIONING_STATUS_NAME)
