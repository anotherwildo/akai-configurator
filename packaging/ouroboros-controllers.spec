# Built on Fedora Copr. The version comes from pyproject.toml (see .copr/Makefile);
# the fallback below is only used for a manual rpmbuild.
%global fallback_version 2.2.0

Name:           ouroboros-controllers
Version:        %{?pkg_version}%{!?pkg_version:%{fallback_version}}
Release:        1%{?dist}
Summary:        Set up the Akai MIDImix and MPD218 and the Morningstar MC6 Pro for Ouroboros and Bitwig

License:        GPL-3.0-or-later
URL:            https://github.com/anotherwildo/ouroboros-controllers
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  python3-devel
BuildRequires:  desktop-file-utils
BuildRequires:  python3dist(pytest)

Requires:       alsa-utils
# Formerly Akai Configurator: take its place on upgrade.
Obsoletes:      akai-configurator < 2.0.0
Provides:       akai-configurator = %{version}-%{release}

%description
Ouroboros Controllers (formerly Akai Configurator) sets up MIDI controllers on
Linux: presets for the Akai MIDImix and MPD218 and banks for the Morningstar MC6
Pro, sent to the hardware through ALSA's amidi tool. It maps them to the
Ouroboros looper and exports matching Bitwig Studio controller scripts.

%prep
%autosetup -n %{name}-%{version}
sed -i 's|^Exec=@EXEC@|Exec=ouroboros-controllers|' data/ouroboros-controllers.desktop

%generate_buildrequires
%pyproject_buildrequires

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files -L ouroboros_controllers
desktop-file-install --dir=%{buildroot}%{_datadir}/applications \
    data/ouroboros-controllers.desktop
install -Dpm 0644 data/ouroboros-controllers.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/ouroboros-controllers.svg

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/ouroboros-controllers.desktop
%pyproject_check_import -e 'ouroboros_controllers.gui*'
export QT_QPA_PLATFORM=offscreen
%pytest -v tests

%files -f %{pyproject_files}
%license LICENSE
%doc README.md
%{_bindir}/ouroboros-controllers
%{_bindir}/akai-configurator
%{_datadir}/applications/ouroboros-controllers.desktop
%{_datadir}/icons/hicolor/scalable/apps/ouroboros-controllers.svg

%changelog
* Sun Dec 27 2026 anotherwildo - 2.2.0-1
- Ouroboros Controllers for macOS and Windows

* Sun Dec 20 2026 anotherwildo - 2.1.0-1
- Help › Ask the Tutor: learn Ouroboros Controllers with a local AI tutor through Ollama, answering
  from this app's manual (optional: it appears only while Ollama is running)

* Sun Dec 20 2026 anotherwildo - 2.0.0-1
- Renamed from Akai Configurator to Ouroboros Controllers (akai-configurator still starts it)
- MC6 Pro tab: edit all 24 switches (names, colours, CC/PC messages), write banks to the pedal,
  read names back, save and open bank files, Ouroboros and Bitwig layouts
- MC6 Pro Bitwig script with switch lights that follow Bitwig
- Installed together with Ouroboros

* Sat Dec 19 2026 anotherwildo - 1.1.0-1
- Ouroboros tab: map MIDImix and MPD218 controls to looper actions and export an Ouroboros MIDI map

* Sat Dec 19 2026 anotherwildo - 1.0.1-1
- install.sh supports Debian/Ubuntu (apt) and Arch (pacman) as well as Fedora
- Help: Support Wildo's World

* Wed Dec 09 2026 anotherwildo - 1.0.0-1
- First RPM package, built on Fedora Copr
