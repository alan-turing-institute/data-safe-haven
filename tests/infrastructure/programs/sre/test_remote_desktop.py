from typing import Any

import pulumi
import pytest
from packaging.version import Version

from data_safe_haven.infrastructure.programs.sre.remote_desktop import (
    SRERemoteDesktopComponent,
    SRERemoteDesktopProps,
)
from tests.infrastructure.programs.resource_assertions import assert_equal


def guacamole_user_sync_container(containers: list[Any]) -> dict[str, Any]:
    return next(
        container
        for container in containers
        if container["name"] == "guacamole-user-sync"
    )


def container_log_level(containers: list[Any], name: str) -> str:
    container = next(container for container in containers if container["name"] == name)
    return next(
        env["value"]
        for env in container["environment_variables"]
        if env["name"] == "LOG_LEVEL"
    )


def group_permissions(value: str) -> dict[str, set[str]]:
    return {
        group_name: set(permissions.split(","))
        for group_name, permissions in (entry.split("=") for entry in value.split(";"))
    }


class TestSRERemoteDesktopProps:
    @pulumi.runtime.test
    def test_guacamole_user_sync_image_version(
        self, remote_desktop_component: SRERemoteDesktopComponent
    ) -> Any:
        def check(containers: list[Any]) -> None:
            container = guacamole_user_sync_container(containers)
            image, _, tag = container["image"].rpartition(":")
            assert_equal("ghcr.io/alan-turing-institute/guacamole-user-sync", image)
            assert Version(tag) >= Version("0.8.1")

        return remote_desktop_component.container_group.containers.apply(check)

    @pulumi.runtime.test
    def test_guacamole_group_permissions_env_var_present(
        self, remote_desktop_component: SRERemoteDesktopComponent
    ) -> Any:
        def check(containers: list[Any]) -> None:
            container = guacamole_user_sync_container(containers)
            env_var = next(
                env
                for env in container["environment_variables"]
                if env["name"] == "GUACAMOLE_GROUP_PERMISSIONS"
            )
            assert env_var["value"]
            assert env_var.get("secure_value") is None

        return remote_desktop_component.container_group.containers.apply(check)

    @pulumi.runtime.test
    def test_guacamole_group_permissions_admin_group(
        self,
        admin_group_name: str,
        remote_desktop_component: SRERemoteDesktopComponent,
    ) -> Any:
        def check(containers: list[Any]) -> None:
            container = guacamole_user_sync_container(containers)
            value = next(
                env["value"]
                for env in container["environment_variables"]
                if env["name"] == "GUACAMOLE_GROUP_PERMISSIONS"
            )
            assert_equal(
                {"READ", "UPDATE", "DELETE", "ADMINISTER"},
                group_permissions(value)[admin_group_name],
            )

        return remote_desktop_component.container_group.containers.apply(check)

    @pulumi.runtime.test
    def test_guacamole_group_permissions_user_group(
        self,
        remote_desktop_component: SRERemoteDesktopComponent,
        user_group_name: str,
    ) -> Any:
        def check(containers: list[Any]) -> None:
            container = guacamole_user_sync_container(containers)
            value = next(
                env["value"]
                for env in container["environment_variables"]
                if env["name"] == "GUACAMOLE_GROUP_PERMISSIONS"
            )
            assert_equal({"READ"}, group_permissions(value)[user_group_name])

        return remote_desktop_component.container_group.containers.apply(check)

    @pulumi.runtime.test
    def test_guacamole_group_permissions_no_extra_groups(
        self,
        admin_group_name: str,
        remote_desktop_component: SRERemoteDesktopComponent,
        user_group_name: str,
    ) -> Any:
        def check(containers: list[Any]) -> None:
            container = guacamole_user_sync_container(containers)
            value = next(
                env["value"]
                for env in container["environment_variables"]
                if env["name"] == "GUACAMOLE_GROUP_PERMISSIONS"
            )
            assert_equal(
                {admin_group_name, user_group_name},
                set(group_permissions(value).keys()),
            )

        return remote_desktop_component.container_group.containers.apply(check)

    @pytest.mark.parametrize(
        "log_level,result",
        [
            ["error", "error"],
            ["warn", "warning"],
            ["info", "info"],
            ["debug", "debug"],
            ["trace", "trace"],
            ["warning", "warning"],
        ],
    )
    def test_guacd_log_level_convert(self, log_level: str, result: str) -> None:
        assert_equal(result, SRERemoteDesktopProps.guacd_log_level_convert(log_level))

    @pytest.mark.parametrize(
        "log_level,guacamole_log_level,guacd_log_level",
        [
            ["warn", "warn", "warning"],
            ["info;guacamole=warn", "warn", "warning"],
            ["warn;guacamole=info", "info", "info"],
            ["debug", "debug", "debug"],
        ],
    )
    @pulumi.runtime.test
    def test_guacd_log_level(
        self,
        remote_desktop_props: SRERemoteDesktopProps,
        stack_name: str,
        tags: dict[str, str],
        log_level: str,
        guacamole_log_level: str,
        guacd_log_level: str,
    ) -> Any:
        remote_desktop_props.log_level = log_level
        remote_desktop_component = SRERemoteDesktopComponent(
            name="remote-desktop-name",
            stack_name=stack_name,
            props=remote_desktop_props,
            tags=tags,
        )

        def check(containers: list[Any]) -> None:
            assert_equal(
                guacamole_log_level, container_log_level(containers, "guacamole")
            )
            assert_equal(guacd_log_level, container_log_level(containers, "guacd"))

        return remote_desktop_component.container_group.containers.apply(check)
