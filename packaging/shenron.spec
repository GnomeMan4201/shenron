# pySigma is packaged in neither Fedora nor EPEL, so it is bundled.
%global pysigma_version 1.5.0
%global pysigma_sha256  2c258cf676d2896c94279fb54c7eea664118cf08285bde122b4df75cc7b6b194

Name:           shenron
Version:        0.4.5
Release:        1%{?dist}
Summary:        Synthetic telemetry and brittleness scoring for detection rules

# SHENRON is MIT; the bundled pySigma is LGPL-2.1-only
License:        MIT AND LGPL-2.1-only
URL:            https://github.com/GnomeMan4201/shenron
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz
Source1:        https://files.pythonhosted.org/packages/source/p/pysigma/pysigma-%{pysigma_version}.tar.gz

BuildArch:      noarch

BuildRequires:  python3-devel
# Runtime dependencies, needed by the test suite
BuildRequires:  python3-jinja2
BuildRequires:  python3-packaging
BuildRequires:  python3-pyparsing
BuildRequires:  python3-pyyaml
BuildRequires:  python3-requests
BuildRequires:  python3-typing-extensions
BuildRequires:  python3-faker
BuildRequires:  python3-pytest
BuildRequires:  git-core

Requires:       python3 >= 3.10
Requires:       python3-jinja2
Requires:       python3-packaging
Requires:       python3-pyparsing
Requires:       python3-pyyaml
Requires:       python3-requests
Requires:       python3-typing-extensions

Provides:       bundled(python3dist(pysigma)) = %{pysigma_version}

%description
SHENRON generates synthetic JSONL telemetry shaped like adversary behavior and
measures how Sigma detection rules respond, including how detections change when
the evidence is mutated. The simulation layers are designed to contain no
payloads, exploit code or live network activity.

%prep
echo "%{pysigma_sha256}  %{SOURCE1}" | sha256sum -c -
%autosetup -n %{name}-%{version} -a 1
cp -p pysigma-%{pysigma_version}/LICENSE LICENSE.pysigma

%build
# Pure Python application, installed to a private directory: its top-level
# modules ("core", "schemas") are too generic for site-packages.

%install
appdir=%{buildroot}%{_datadir}/%{name}
install -d "$appdir/vendor" "$appdir/artifacts"
cp -pr core schemas sigma assumptions scenarios taxonomy "$appdir/"
cp -pr artifacts/demo "$appdir/artifacts/"
install -pm 0644 shenron.py shenron_manifest.json shenron.config.yml \
    pyproject.toml "$appdir/"
cp -pr pysigma-%{pysigma_version}/sigma "$appdir/vendor/"
find "$appdir" -name __pycache__ -prune -exec rm -r {} +
find "$appdir" -type f -exec chmod 0644 {} +
# Private modules are run by the interpreter, never executed directly
find "$appdir" -name '*.py' -exec sed -i '1{/^#!/d}' {} +
install -Dpm 0755 packaging/shenron.sh %{buildroot}%{_bindir}/%{name}
install -d %{buildroot}%{_docdir}/%{name}
install -pm 0644 README.md CHANGELOG.md SECURITY.md packaging/RPM.md \
    %{buildroot}%{_docdir}/%{name}/
# The safety documents that README.md and SECURITY.md link to
install -d %{buildroot}%{_docdir}/%{name}/docs/assurance
install -pm 0644 docs/SAFETY_MODEL.md docs/RELEASE_NOTES_v%{version}.md %{buildroot}%{_docdir}/%{name}/docs/
install -pm 0644 docs/assurance/*.md %{buildroot}%{_docdir}/%{name}/docs/assurance/
%py_byte_compile %{python3} "$appdir"

%check
cmp packaging/RPM.md %{buildroot}%{_docdir}/%{name}/RPM.md
export PYTHONPATH="$PWD/pysigma-%{pysigma_version}" SHENRON_HOME="$PWD/.test-home"
%{python3} -m pytest tests -q -p no:cacheprovider

%files
%license LICENSE LICENSE.pysigma
%doc %{_docdir}/%{name}/
%{_bindir}/%{name}
%{_datadir}/%{name}/

%changelog
* Sun Dec 27 2026 GnomeMan4201 <badbanana@proton.me> - 0.4.5-1
- Initial RPM package
