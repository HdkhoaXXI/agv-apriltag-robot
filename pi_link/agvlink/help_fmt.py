"""Mau tro giup dung chung cho moi lenh / tool cua du an (xem docs/HELP_TEMPLATE.md).

Khong con chuoi tieng Anh mac dinh cua argparse: "usage:", "options:",
"positional arguments:", "show this help message and exit".
Thu tu muc co dinh: Dung -> Lenh con -> Tham so -> Tuy chon -> Vi du -> Luu y -> Xem them.
Muc nao khong co thi bo han tieu de.

Dung:
    from agvlink.help_fmt import make_parser
    ap = make_parser("Agvlog", "Xem log ket noi ESP32",
                     dung=["Agvlog [-n N] [-f] [-e]"],
                     vi_du=[("Agvlog -n 20", "20 dong cuoi")],
                     xem_them=["Agvlink --help", "pi_link/README.md"])

Ten (prog) luon la TEN LENH TAT nguoi dung go (Agvlink, Agvlog, Agvflash...),
khong phai ten chuong trinh ben duoi (agvlink, flash_gpio.py...).
"""

import argparse
import sys as _sys

WIDTH = 98          # dong tro giup toi da 100 ky tu
HELP_COL = 26       # cot mo ta bat dau o day (tinh ca 2 space thut dau)

NHAN_LENH_CON = "Lenh con"
NHAN_THAM_SO = "Tham so"
NHAN_TUY_CHON = "Tuy chon"
HELP_HELP = "In tro giup nay"
HELP_ALL_HELP = "In tro giup day du (ke ca co ky thuat)"
_THU_TU = (NHAN_LENH_CON, NHAN_THAM_SO, NHAN_TUY_CHON)


class HelpFormatter(argparse.HelpFormatter):
    """Nhan tieng Viet, usage -> 'Dung:', khong xuong dong lai epilog."""

    def __init__(self, prog, indent_increment=2, max_help_position=HELP_COL, width=WIDTH):
        super().__init__(prog, indent_increment, max_help_position, width)

    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, prefix="Dung:  " if prefix is None else prefix)

    def _fill_text(self, text, width, indent):
        # giu nguyen xuong dong cua description / epilog
        return "\n".join(indent + line for line in text.splitlines())

    def _format_action(self, action):
        txt = super()._format_action(action)
        if isinstance(action, argparse._SubParsersAction):
            # bo dong metavar "{run,status,...}", lui cac lenh con ve 2 space
            dong = [d[2:] if d.startswith("    ") else d
                    for d in txt.splitlines()[1:] if d.strip()]
            return "\n".join(dong) + "\n" if dong else ""
        return txt

    def _format_action_invocation(self, action):
        # "-n N, --so-dong N" -> "-n, --so-dong N" cho gon
        if not action.option_strings or action.nargs == 0:
            return super()._format_action_invocation(action)
        var = self._format_args(action, self._get_default_metavar_for_optional(action))
        return "%s %s" % (", ".join(action.option_strings), var)


class Parser(argparse.ArgumentParser):
    """ArgumentParser theo mau: tu them -h, sap lai thu tu muc, loi tieng Viet.

    Co the AN bot co ky thuat khoi `--help` bang `an_co()`: chung chi hien o `--help-all`
    (mot dong moi co), con phan giai thich dai thi de trong tai lieu.
    """

    epilog_all = None          # epilog rieng cho --help-all (None = dung epilog thuong)

    def _doi_an(self):
        """Doi qua lai giua phan help that va argparse.SUPPRESS cua cac co da an."""
        for a in self._actions:
            if hasattr(a, "_help_an"):
                a.help, a._help_an = a._help_an, a.help

    def format_help_all(self):
        """Tro giup DAY DU: hien ca cac co da an + epilog day du."""
        self._doi_an()
        goc, self.epilog = self.epilog, self.epilog_all or self.epilog
        try:
            return self.format_help()
        finally:
            self.epilog = goc
            self._doi_an()

    def print_help_all(self, file=None):
        self._print_message(self.format_help_all(), file or _sys.stdout)

    def format_help(self):
        """Mo ta dung dau (truoc 'Dung:'), roi cac muc theo thu tu co dinh."""
        order = {ten: i for i, ten in enumerate(_THU_TU)}
        self._action_groups.sort(key=lambda g: order.get(g.title, len(order)))
        f = self._get_formatter()
        f.add_text(self.description)
        f.add_usage(self.usage, self._actions, self._mutually_exclusive_groups)
        for g in self._action_groups:
            if not g._group_actions:
                continue
            f.start_section(g.title)
            f.add_text(g.description)
            f.add_arguments(g._group_actions)
            f.end_section()
        f.add_text(self.epilog)
        return f.format_help()

    def error(self, message):
        self.exit(2, "%s: loi: %s\nGo '%s --help' de xem tro giup.\n"
                  % (self.prog, message, self.prog))


class _HelpAllAction(argparse.Action):
    """`--help-all`: in tro giup day du roi thoat (khong chay gi)."""

    def __init__(self, option_strings, dest, help=HELP_ALL_HELP):     # noqa: A002
        super().__init__(option_strings, dest=dest, nargs=0, default=argparse.SUPPRESS, help=help)

    def __call__(self, parser, namespace, values, option_string=None):
        parser.print_help_all()
        parser.exit()


def an_help(ap, *ten):
    """An mot co SAN CO khoi `--help` (van hien o `--help-all`), vd `-h` / `--help`.

    Dung khi bang tro giup ngan phai that ngan: co van hoat dong y nhu cu.
    """
    for a in ap._actions:
        if any(t in a.option_strings for t in ten):
            a._help_an, a.help = a.help, argparse.SUPPRESS
    return ap


def dat_help(ap, ten, mo_ta):
    """Doi dong mo ta cua mot co san co (vd `--help-all`)."""
    for a in ap._actions:
        if ten in a.option_strings:
            a.help = mo_ta
    return ap


def an_co(ap, *args, **kw):
    """Them mot co CHI hien o `--help-all` (khong hien o `--help`).

    Co VAN HOAT DONG y nhu cu - chi an khoi bang tro giup ngan.
    """
    h = kw.pop("help", None)
    a = ap.add_argument(*args, help=argparse.SUPPRESS, **kw)
    a._help_an = h
    return a


def _khoi(tieu_de, muc):
    """Mot muc cua epilog: list[str] hoac list[(nhan, mo ta)] -> cac dong da dong cot."""
    if not muc:
        return []
    dong = ["%s:" % tieu_de]
    cap = [m for m in muc if isinstance(m, (tuple, list))]
    rong = max((len(c[0]) for c in cap), default=0)
    rong = min(max(rong + 1, 10), HELP_COL - 2)
    for m in muc:
        if isinstance(m, (tuple, list)):
            dong.append("  %-*s %s" % (rong, m[0], ("# " + m[1]) if m[1] else ""))
        else:
            dong.append("  %s" % m)
    return [d.rstrip() for d in dong]


def epilog(vi_du=(), luu_y=(), xem_them=()):
    """Khoi Vi du / Luu y / Xem them theo dung thu tu mau."""
    dong = []
    dong += _khoi("Vi du", list(vi_du))
    dong += _khoi("Luu y", list(luu_y))
    if xem_them:
        dong.append("Xem them: %s" % ", ".join(xem_them))
    return "\n".join(dong)


def make_parser(prog, mota, dung=(), vi_du=(), luu_y=(), xem_them=(), help_all=False,
                vi_du_them=(), luu_y_them=(), xem_them_them=(), **kw):
    """Parser theo mau. prog = ten lenh tat viet HOA, mota = 1 dong.

    dung: moi dang goi 1 dong (bo trong -> argparse tu sinh).
    help_all: them co `--help-all`; `vi_du_them` / `luu_y_them` CHI hien o `--help-all`
    (dung cho lenh co nhieu co ky thuat - xem `an_co`).
    """
    kw.pop("formatter_class", None)
    kw.pop("add_help", None)
    ap = Parser(
        prog=prog,
        description="%s - %s" % (prog, mota),
        usage="\n       ".join(dung) if dung else None,
        epilog=epilog(vi_du, luu_y, xem_them) or None,
        formatter_class=HelpFormatter,
        add_help=False,
        **kw,
    )
    ap.add_argument("-h", "--help", action="help", help=HELP_HELP)
    if help_all:
        ap.epilog_all = epilog(list(vi_du) + list(vi_du_them),
                               list(luu_y) + list(luu_y_them),
                               list(xem_them) + list(xem_them_them)) or None
        ap.add_argument("--help-all", action=_HelpAllAction)
    ap._positionals.title = NHAN_THAM_SO
    ap._optionals.title = NHAN_TUY_CHON
    return ap


def add_subparsers(ap, **kw):
    """Nhom lenh con dung nhan tieng Viet."""
    kw.setdefault("title", NHAN_LENH_CON)
    kw.setdefault("metavar", "<lenh con>")
    return ap.add_subparsers(**kw)


def add_parser(sub, ten, prog, mota, dung=(), vi_du=(), luu_y=(), xem_them=(), **kw):
    """Mot lenh con theo mau; prog = ten lenh tat day du, vd 'Agvlink log'."""
    kw.pop("formatter_class", None)
    kw.pop("add_help", None)
    p = sub.add_parser(
        ten,
        prog=prog,
        help=mota,
        description="%s - %s" % (prog, mota),
        usage="\n       ".join(dung) if dung else None,
        epilog=epilog(vi_du, luu_y, xem_them) or None,
        formatter_class=HelpFormatter,
        add_help=False,
        **kw,
    )
    p.add_argument("-h", "--help", action="help", help=HELP_HELP)
    p._positionals.title = NHAN_THAM_SO
    p._optionals.title = NHAN_TUY_CHON
    return p
