import test from "node:test";
import assert from "node:assert/strict";
import {
  VIETNAM_PROVINCES,
  DATASET_VERSION,
  foldText,
  matchProvinces,
  POPULAR_PROVINCES,
  allProvincesSorted,
  provinceHint,
  compareVietnamese,
} from "./provinces.js";

test("the list has the 11 supported provincial-level units from destinations.json, with accents", () => {
  assert.equal(DATASET_VERSION, "v5.2.0");
  assert.equal(VIETNAM_PROVINCES.length, 11);
  assert.equal(new Set(VIETNAM_PROVINCES).size, 11);
  for (const name of [
    "An Giang", "Đà Nẵng", "Hà Nội", "Hồ Chí Minh", "Huế",
    "Khánh Hoà", "Lâm Đồng", "Lào Cai", "Ninh Bình", "Quảng Ninh", "Quảng Trị",
  ]) {
    assert.ok(VIETNAM_PROVINCES.includes(name), name);
  }
  for (const unsupported of ["Hải Phòng", "Cần Thơ", "Hà Tĩnh", "Cà Mau", "Quảng Nam", "Bình Dương", "Kon Tum", "Hà Giang", "Bà Rịa - Vũng Tàu"]) {
    assert.equal(VIETNAM_PROVINCES.includes(unsupported), false, unsupported);
  }
});

test("folding ignores case, Vietnamese accents (including đ) and extra spaces", () => {
  assert.equal(foldText("  Thành phố  Hồ Chí Minh "), "thanh pho ho chi minh");
  assert.equal(foldText("Đà Nẵng"), "da nang");
  assert.equal(foldText("ĐẮK LẮK"), "dak lak");
});

test("popular destinations and the supported list use accented names in Vietnamese order", () => {
  assert.deepEqual([...POPULAR_PROVINCES], ["Hồ Chí Minh", "Hà Nội", "Đà Nẵng", "Huế", "Lâm Đồng"]);
  const all = allProvincesSorted();
  assert.equal(all.length, 11);
  assert.deepEqual(all, [...all].sort(compareVietnamese));
  assert.ok(all.includes("Huế") && all.includes("Lâm Đồng"));
  assert.equal(provinceHint("Lâm Đồng"), "Da Lat · Vietnam");
  assert.equal(provinceHint("Khánh Hoà"), "Nha Trang · Vietnam");
  assert.equal(provinceHint("Huế"), "Vietnam");
});

test("matching is prefix-first, accent-insensitive, and limited to the 11 supported provinces", () => {
  const h = matchProvinces("h");
  assert.ok(h.includes("Huế"));
  assert.deepEqual(h, ["Hà Nội", "Hồ Chí Minh", "Huế", "Khánh Hoà"]);
  assert.equal(h.some(name => /phường|xã|đặc khu/i.test(name)), false);
  assert.deepEqual(matchProvinces("Hà"), matchProvinces("ha"));
  assert.deepEqual(matchProvinces("HÀ NỘI"), ["Hà Nội"]);
  assert.ok(matchProvinces("đà").includes("Đà Nẵng"));
  assert.deepEqual(matchProvinces("Huế"), ["Huế"]);
  assert.deepEqual(matchProvinces("ninh"), ["Ninh Bình", "Quảng Ninh"], "Whole-name prefix before later-word prefix");
  assert.deepEqual(matchProvinces("hanoi"), ["Hà Nội"]);
  assert.deepEqual(matchProvinces("Ha Noi"), ["Hà Nội"]);
  assert.deepEqual(matchProvinces("saigon"), ["Hồ Chí Minh"]);
  assert.deepEqual(matchProvinces("hcm"), ["Hồ Chí Minh"]);
  assert.deepEqual(matchProvinces("Thua Thien Hue"), ["Huế"]);
  assert.deepEqual(matchProvinces("da lat"), ["Lâm Đồng"]);
  assert.deepEqual(matchProvinces("Đà Lạt"), ["Lâm Đồng"]);
  assert.deepEqual(matchProvinces("nha trang"), ["Khánh Hoà"]);
});

test("thu does not suggest wards, and unknown text has no match", () => {
  const thu = matchProvinces("thu");
  assert.deepEqual(thu, ["Huế"], "Thua Thien Hue alias may match, but no wards");
  assert.equal(thu.some(name => /phường|thuận hoá/i.test(name)), false);
  assert.deepEqual(matchProvinces(""), []);
  assert.deepEqual(matchProvinces("   "), []);
  assert.deepEqual(matchProvinces("inh"), [], "Text in the middle of a word does not match");
  assert.equal(matchProvinces("anh").includes("Khánh Hoà"), false, "Mid-word text in Khánh Hoà does not match");
  assert.deepEqual(matchProvinces("Da Lat town"), []);
  assert.deepEqual(matchProvinces("Sa Pa town"), []);
});
