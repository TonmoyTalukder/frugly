"""A project of two or three files for each language that few projects have, and the links that a parser must find."""

PROJECTS = {
    "lua": ({
        "lib/money.lua": "local M = {}\nfunction M.round_cents(x)\n  return x\nend\nreturn M\n",
        "shop.lua": "local money = require('lib.money')\nlocal Cart = {}\nfunction Cart:check() end\n"
                    "function Cart:pay(x)\n  self:check()\n  return money.round_cents(x)\nend\n",
    }, {("pay", "round_cents"), ("pay", "check")}),
    "elixir": ({
        "lib/shop/money.ex": "defmodule Shop.Money do\n  def round(x), do: x\n  def round(x, _n), do: x\nend\n",
        "lib/bank/money.ex": "defmodule Bank.Money do\n  def round(x), do: x\nend\n",
        "lib/shop/orders.ex": "defmodule Shop.Orders do\n  alias Shop.Money\n\n  def create(x) do\n    check(x)\n"
                              "    x |> Money.round()\n  end\n\n  defp check(x), do: x\nend\n",
    }, {("create", "round"), ("create", "check")}),
    "haskell": ({
        "src/Shop/Money.hs": "module Shop.Money where\n\nroundCents :: Int -> Int\nroundCents 0 = 0\nroundCents x = x\n",
        "src/Shop/Orders.hs": "module Shop.Orders where\n\nimport qualified Shop.Money as M\n\n"
                              "total xs = M.roundCents (sum xs)\nshow' x = print $ total x\n",
    }, {("total", "roundCents"), ("show'", "total")}),
    "julia": ({
        "src/money.jl": "module Money\nround_cents(x::Int) = x\nend\n",
        "src/shop.jl": "include(\"money.jl\")\n\nfunction total(x)\n    Money.round_cents(x)\nend\n\n"
                       "show_it!(x) = total(x)\n",
    }, {("total", "round_cents"), ("show_it!", "total")}),
    "ocaml": ({
        "lib/money.ml": "let round x = x + 0\n",
        "lib/shop.ml": "let total x = Money.round x\n\nlet print_it x = x |> total\n",
    }, {("total", "round"), ("print_it", "total")}),
    "perl": ({
        "lib/Shop/Money.pm": "package Shop::Money;\nsub new { return bless {}, shift }\nsub round { return 1 }\n1;\n",
        "lib/Shop/Orders.pm": "package Shop::Orders;\nuse Shop::Money;\nsub check { 1 }\nsub create {\n"
                              "  my ($self) = @_;\n  $self->check(1);\n  my $m = Shop::Money->new(1);\n"
                              "  return $m->round(2);\n}\n1;\n",
    }, {("create", "round"), ("create", "check"), ("create", "new")}),
    "zig": ({
        "src/money.zig": "pub fn round(x: u32) u32 {\n    return x;\n}\n",
        "src/shop.zig": "const money = @import(\"money.zig\");\n\nconst Order = struct {\n    total: u32,\n\n"
                        "    fn check(self: *Order) void {\n        _ = self;\n    }\n\n"
                        "    pub fn pay(self: *Order) u32 {\n        self.check();\n        return money.round(1);\n    }\n};\n",
    }, {("pay", "round"), ("pay", "check")}),
    "groovy": ({
        "src/Repo.groovy": "class Repo {\n  def saveOrder(x) { return x }\n}\n",
        "src/Service.groovy": "class Service {\n  private Repo repo\n\n  def create(x) {\n    repo.saveOrder(x)\n  }\n}\n",
    }, {("create", "saveOrder")}),
    "objc": ({
        "Repo.h": "#import <Foundation/Foundation.h>\n@interface Repo : NSObject\n- (void)saveOrder:(int)x;\n@end\n",
        "Repo.m": "#import \"Repo.h\"\n@implementation Repo\n- (void)saveOrder:(int)x {\n}\n@end\n",
        "Service.m": "#import \"Repo.h\"\n@interface Service ()\n@property (nonatomic) Repo *repo;\n@end\n"
                     "@implementation Service\n- (void)check {\n}\n- (void)create {\n  [self check];\n"
                     "  [self.repo saveOrder:1];\n}\n@end\n",
    }, {("create", "saveOrder"), ("create", "check")}),
    "solidity": ({
        "contracts/Base.sol": "contract Base {\n  modifier onlyOwner() { _; }\n  function check() internal {}\n}\n",
        "contracts/Shop.sol": "import \"./Base.sol\";\n\ncontract Shop is Base {\n  event Paid(uint a);\n\n"
                              "  function pay(uint a) public onlyOwner {\n    check();\n    emit Paid(a);\n  }\n}\n",
    }, {("pay", "onlyOwner"), ("pay", "check"), ("pay", "Paid"), ("Shop", "Base")}),
    "hcl": ({
        "net/vars.tf": "variable \"region\" {\n  type = string\n}\n\nlocals {\n  zone = \"a\"\n}\n",
        "net/main.tf": "resource \"aws_vpc\" \"main\" {\n  region = var.region\n  name   = \"x-${local.zone}\"\n}\n\n"
                       "output \"vpc\" {\n  value = aws_vpc.main.id\n}\n",
        "app/vars.tf": "variable \"region\" {\n}\n",
    }, {("main", "region"), ("main", "zone"), ("vpc", "main")}),
    "powershell": ({
        "lib/Money.ps1": "function Get-Cents($x) {\n  return $x\n}\n",
        "shop.ps1": ". $PSScriptRoot/lib/Money.ps1\n\nfunction Write-Total($x) {\n  Get-Cents $x | Out-Host\n}\n",
    }, {("Write-Total", "Get-Cents")}),
    "fsharp": ({
        "src/Money.fs": "module Shop.Money\n\nlet round x = x\n",
        "src/Orders.fs": "module Shop.Orders\n\nopen Shop\n\nlet total x = Money.round x\n\nlet show x = x |> total\n",
    }, {("total", "round"), ("show", "total")}),
    "gdscript": ({
        "cart.gd": "class_name Cart\nextends Node\n\nfunc check():\n\tpass\n\nfunc pay():\n\tcheck()\n",
        "player.gd": "extends Node\n\nvar cart: Cart\n\nfunc buy():\n\tcart.pay()\n\tself.rest()\n\nfunc rest():\n\tpass\n",
    }, {("buy", "pay"), ("pay", "check"), ("buy", "rest")}),
    "fortran": ({
        "src/money.f90": "module money\ncontains\n  function round_it(x) result(r)\n    r = x\n  end function\nend module\n",
        "src/shop.f90": "module shop\n  use money\ncontains\n  subroutine total(x)\n    y = round_it(x)\n"
                        "    call show(y)\n  end subroutine\n  subroutine show(x)\n  end subroutine\nend module\n",
    }, {("total", "round_it"), ("total", "show")}),
}
