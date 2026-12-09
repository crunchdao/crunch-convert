import urllib.parse
from abc import ABC, abstractmethod
from typing import Literal, overload

import requests

from crunch_convert._model import RequirementLanguage
from crunch_convert.requirements_txt._model import NamedRequirement
from crunch_convert.requirements_txt._whitelist import Whitelist


@overload
def freeze(
    requirements: list[NamedRequirement],
    *,
    freeze_only_if_required: Literal[True],
    whitelist: Whitelist,
    version_finder: "VersionFinder",
) -> list[NamedRequirement]:
    ...  # pragma: no cover


@overload
def freeze(
    requirements: list[NamedRequirement],
    *,
    freeze_only_if_required: Literal[False],
    version_finder: "VersionFinder",
) -> list[NamedRequirement]:
    ...  # pragma: no cover


def freeze(
    requirements: list[NamedRequirement],
    *,
    freeze_only_if_required: bool,
    whitelist: Whitelist | None = None,
    version_finder: "VersionFinder",
) -> list[NamedRequirement]:
    frozen_requirements: list[NamedRequirement] = []

    for requirement in requirements:
        latest_version = _get_latest_version(
            whitelist=whitelist,
            requirement=requirement,
            version_finder=version_finder,
            freeze_only_if_required=freeze_only_if_required,
        )

        if latest_version is not None:
            requirement = NamedRequirement(
                name=requirement.name,
                extras=requirement.extras,
                specs=[f"=={latest_version}"],
                language=requirement.language,
                marker=requirement.marker,
            )

        frozen_requirements.append(requirement)

    return frozen_requirements


def _get_latest_version(
    *,
    whitelist: Whitelist | None = None,
    requirement: NamedRequirement,
    version_finder: "VersionFinder",
    freeze_only_if_required: bool = True,
) -> str | None:
    # don't overwrite existing specs
    if requirement.specs:
        return None

    if freeze_only_if_required:
        assert whitelist is not None

        library = whitelist.find_library(
            language=requirement.language,
            name=requirement.name,
        )

        # not whitelisted?
        if library is None:
            return None

        # not required to be frozen
        if not library.freeze:
            return None

    return version_finder.find_latest(
        name=requirement.name,
    )


class VersionFinder(ABC):

    @abstractmethod
    def find_latest(
        self,
        *,
        language: RequirementLanguage = RequirementLanguage.PYTHON,
        name: str
    ) -> str | None:
        ...  # pragma: no cover


class CrunchHubVersionFinder(VersionFinder):

    def __init__(
        self,
        *,
        api_base_url: str = "https://api.hub.crunchdao.com/",
    ):
        super().__init__()

        self._api_base_url = api_base_url

    def find_latest(
        self,
        *,
        language: RequirementLanguage = RequirementLanguage.PYTHON,
        name: str
    ) -> str | None:
        response = requests.get(
            urllib.parse.urljoin(self._api_base_url, f"/v1/libraries/{language.name}/{name}/latest"),
            params={
                "language": language.value,
                "name": name
            },
        )

        if response.status_code != 200:
            return None

        body = response.json()
        return body.get("version")


class LocalSitePackageVersionFinder(VersionFinder):

    def find_latest(
        self,
        *,
        language: RequirementLanguage = RequirementLanguage.PYTHON,
        name: str
    ) -> str | None:
        if language != RequirementLanguage.PYTHON:
            return None

        from importlib.metadata import PackageNotFoundError, distribution  # late import

        try:
            version = distribution(name).version
        except PackageNotFoundError:
            return None

        # a local version (like `2.5.1+cu121` from the pytorch index) cannot be installed from pypi
        return version.split("+", 1)[0]
