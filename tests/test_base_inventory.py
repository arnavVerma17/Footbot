from src.base_inventory import inventory


def test_inventory_distinguishes_perl_source_package_from_specific_module_presence():
    def fake_run(args):
        if args[0] == "dpkg-query":
            return ("perl-base:amd64\tperl\t5.40.1-6+deb13u1\tinstalled\n"
                    "perl-modules-5.40\tperl\t5.40.1-6+deb13u1\tconfig-files\n"
                    "other\tother\t1.0\tinstalled\n")
        assert args[0] == "perl" and "@INC" in args[-1]
        return "/usr/lib/perl-base\n/usr/share/perl/5.40\n.\n"

    output = inventory(fake_run, lambda p: p.as_posix() == "/usr/lib/perl-base/File/Path.pm")
    assert output["package_inventory"] == "checked"
    assert output["perl_source_packages"] == [
        {"package": "perl-base:amd64", "source": "perl", "version": "5.40.1-6+deb13u1"}]
    status = {m["module"]: m["status"] for m in output["modules"]}
    assert status == {"Module::Load": "not_found_in_default_search_path",
                      "CPAN::Meta::YAML": "not_found_in_default_search_path", "File::Path": "present"}


def test_inventory_failure_is_unknown_not_absent():
    def unavailable(args):
        raise FileNotFoundError()

    output = inventory(unavailable)
    assert output["package_inventory"] == output["perl_search_paths"] == "unavailable"
    assert all(m["status"] == "unknown" for m in output["modules"])
