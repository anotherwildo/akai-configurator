# Built on Fedora Copr. The version comes from pyproject.toml (see .copr/Makefile);
# the fallback below is only used for a manual rpmbuild.
%global fallback_version 1.1.0

Name:           akai-configurator
Version:        %{?pkg_version}%{!?pkg_version:%{fallback_version}}
Release:        1%{?dist}
Summary:        Preset editor for the Akai MIDImix and MPD218, with Ouroboros and Bitwig maps

License:        GPL-3.0-or-later
URL:            https://github.com/anotherwildo/akai-configurator
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  python3-devel
BuildRequires:  desktop-file-utils
BuildRequires:  python3dist(pytest)

Requires:       alsa-utils

%description
Akai Configurator edits presets for the Akai MIDImix and MPD218 controllers
on Linux, sends them to the hardware through ALSA's amidi tool, and exports
matching Bitwig Studio controller scripts.

%prep
%autosetup -n %{name}-%{version}
sed -i 's|^Exec=@EXEC@|Exec=akai-configurator|' data/akai-configurator.desktop

%generate_buildrequires
%pyproject_buildrequires

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files -L akai_configurator
desktop-file-install --dir=%{buildroot}%{_datadir}/applications \
    data/akai-configurator.desktop
install -Dpm 0644 data/akai-configurator.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/akai-configurator.svg

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/akai-configurator.desktop
%pyproject_check_import -e 'akai_configurator.gui*'
export QT_QPA_PLATFORM=offscreen
%pytest -v tests

%files -f %{pyproject_files}
%license LICENSE
%doc README.md
%{_bindir}/akai-configurator
%{_datadir}/applications/akai-configurator.desktop
%{_datadir}/icons/hicolor/scalable/apps/akai-configurator.svg

%changelog
* Sat Dec 19 2026 anotherwildo - 1.1.0-1
- Ouroboros tab: map MIDImix and MPD218 controls to looper actions and export an Ouroboros MIDI map

* Sat Dec 19 2026 anotherwildo - 1.0.1-1
- install.sh supports Debian/Ubuntu (apt) and Arch (pacman) as well as Fedora
- Help: Support Wildo's World

* Wed Dec 09 2026 anotherwildo - 1.0.0-1
- First RPM package, built on Fedora Copr
