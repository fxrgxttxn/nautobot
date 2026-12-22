from django.core.exceptions import PermissionDenied

from nautobot.core.celery import register_jobs
from nautobot.dcim.models import Cable
from nautobot.extras.jobs import DryRunVar, Job
from nautobot.extras.models import Status

name = "System Jobs"

DECOMMISSIONING = "Decommissioning"


class DecommissionCables(Job):
    """Mark cables as Decommissioning when the devices at both ends are Decommissioning."""

    dryrun = DryRunVar()

    class Meta:
        name = "Decommission Cables"
        description = (
            "Set the status of cables to 'Decommissioning' when all devices connected on both ends "
            "of the cable have the 'Decommissioning' status."
        )
        has_sensitive_variables = False

    def run(self, *, dryrun=False):  # pylint: disable=arguments-differ
        if not self.user.has_perm("dcim.change_cable"):
            self.logger.error('User "%s" does not have permission to update Cable records', self.user.username)
            raise PermissionDenied("User does not have update permission for Cable records")

        try:
            cable_status = Status.objects.get_for_model(Cable).get(name=DECOMMISSIONING)
        except Status.DoesNotExist:
            self.logger.error("Status '%s' is not available for Cable records", DECOMMISSIONING)
            raise

        cables = (
            Cable.objects.restrict(self.user, "change")
            .exclude(status=cable_status)
            .select_related("status")
            .prefetch_related("terminations")
        )

        updated = 0
        for cable in cables:
            if self._should_decommission(cable):
                if dryrun:
                    self.logger.info(
                        "Would mark cable as %s if this were not a dry-run",
                        DECOMMISSIONING,
                        extra={"object": cable},
                    )
                else:
                    cable.status = cable_status
                    cable.validated_save()
                    self.logger.info("Marked cable as %s", DECOMMISSIONING, extra={"object": cable})
                updated += 1

        if dryrun:
            self.logger.success("%d cable(s) would be marked as %s", updated, DECOMMISSIONING)
        else:
            self.logger.success("%d cable(s) marked as %s", updated, DECOMMISSIONING)

    @staticmethod
    def _should_decommission(cable):
        """True if both sides have at least one device termination and every such device is Decommissioning."""
        devices_by_side = {"A": [], "B": []}
        for endpoint in cable.terminations.all():
            termination = endpoint.termination
            device = getattr(termination, "device", None)
            if device is None:
                # e.g. circuit termination or power feed; not a device-attached endpoint
                continue
            devices_by_side[endpoint.cable_end].append(device)

        if not devices_by_side["A"] or not devices_by_side["B"]:
            return False
        return all(
            device.status.name == DECOMMISSIONING for devices in devices_by_side.values() for device in devices
        )


jobs = [DecommissionCables]
register_jobs(*jobs)
