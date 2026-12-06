// Curated coordinates for dataset landmarks & eateries without raw lat/lng in JSON,
// plus Vietnam destination center fallbacks for OpenStreetMap rendering.

export const CURATED_PLACE_COORDS = {
  // Hue curated attractions (backend/app/data/Hue/attractions.json)
  ATTR_H_01: [16.3991, 107.5903], // Tomb of Khai Dinh - Nui Chau Chu, Thuy Xuan
  ATTR_H_02: [16.4609, 107.5955], // An Dinh Palace - 97 Phan Dinh Phung
  ATTR_H_03: [16.4698, 107.5784], // Hue Imperial City - 23/8, Phu Xuan
  ATTR_H_04: [16.4765, 107.6008], // Ben Xua Vy Da - alley 73 Nguyen Sinh Cung, Vy Da
  ATTR_H_05: [16.4717, 107.5882], // Dong Ba Market - Tran Hung Dao
  ATTR_H_06: [16.4695, 107.6380], // Tay Ho Conical Hat Village - Phu Ho, Phu Vang
  ATTR_H_07: [16.4637, 107.5844], // Quoc Hoc Hue High School - 12 Le Loi
  ATTR_H_08: [16.4375, 107.5631], // Thuy Xuan Incense Village - Huyen Tran Cong Chua
  ATTR_H_09: [16.4534, 107.5454], // Thien Mu Pagoda - Doi Ha Khe, Kim Long
  ATTR_H_10: [16.4689, 107.5887], // Truong Tien Bridge - Perfume River

  // Hue curated dining (backend/app/data/Hue/restaurants.json)
  REST_H_01: [16.4622, 107.5655], // O Le Hue Rice Cakes - 9/17 alley 104 Kim Long
  REST_H_02: [16.4636, 107.5688], // Huyen Anh - 50 Kim Long
  REST_H_03: [16.4754, 107.5905], // Gia Hoi Bun Giam Nuoc - 02 Chi Lang, Phu Cat
  REST_H_04: [16.4812, 107.6054], // Hoa Dong Clam Restaurant - 64 alley 7 Ung Binh, Con Hen
  REST_H_05: [16.4768, 107.5886], // Me Keo Hue Beef Noodle Soup - 20 Bach Dang
  REST_H_06: [16.4648, 107.5919], // Chan Clay Pot Rice - 1 Nguyen Thai Hoc
  REST_H_07: [16.4659, 107.5908], // O Tho Banh Mi - 14 Tran Cao Van
  REST_H_08: [16.4569, 107.5752], // Thuan Duck Porridge - 94 Bui Thi Xuan
  REST_H_09: [16.4730, 107.5974], // Cam Sweet Soup - 10 Nguyen Sinh Cung, Vy Da
  REST_H_10: [16.4670, 107.5865], // Thuy Nam Pho Thick Noodle Soup - 16 Pham Hong Thai

  // Hue curated accommodations (fallback if ever plotted)
  ACCOM_H_01: [16.4664, 107.5924],
  ACCOM_H_02: [16.4651, 107.5936],
  ACCOM_H_03: [16.4682, 107.5911],
  ACCOM_H_04: [16.4640, 107.5889],
  ACCOM_H_05: [16.4618, 107.5941],
  ACCOM_H_06: [16.4672, 107.5952],
  ACCOM_H_07: [16.4631, 107.5862],
  ACCOM_H_08: [16.4692, 107.5938],
  ACCOM_H_09: [16.4657, 107.5847],
  ACCOM_H_10: [16.4627, 107.5915],
}

export const DESTINATION_CENTERS = {
  H: [16.4637, 107.5909],
  HUE: [16.4637, 107.5909],
  NT: [12.2388, 109.1967],
  NHA_TRANG: [12.2388, 109.1967],
  HCM: [10.7769, 106.7009],
  HO_CHI_MINH: [10.7769, 106.7009],
  VN_01: [21.0285, 105.8542], // Hanoi
  VN_04: [22.6667, 106.2500], // Cao Bang
  VN_08: [21.8233, 105.2180], // Tuyen Quang
  VN_11: [21.3860, 103.0169], // Dien Bien
  VN_12: [22.3964, 103.4582], // Lai Chau
  VN_14: [21.3256, 103.9188], // Son La
  VN_15: [22.4856, 103.9707], // Lao Cai
  VN_19: [21.5942, 105.8482], // Thai Nguyen
  VN_20: [21.8537, 106.7615], // Lang Son
  VN_22: [20.9599, 107.0425], // Quang Ninh
  VN_24: [21.1861, 106.0763], // Bac Ninh
  VN_25: [21.3227, 105.4020], // Phu Tho
  VN_31: [20.8449, 106.6881], // Hai Phong
  VN_33: [20.6464, 106.0511], // Hung Yen
  VN_37: [20.2506, 105.9745], // Ninh Binh
  VN_38: [19.8067, 105.7852], // Thanh Hoa
  VN_40: [18.6796, 105.6813], // Nghe An
  VN_42: [18.3559, 105.8877], // Ha Tinh
  VN_44: [16.8163, 107.1003], // Quang Tri
  VN_48: [16.0544, 108.2022], // Da Nang
  VN_51: [15.1214, 108.8044], // Quang Ngai
  VN_52: [13.9833, 108.0000], // Gia Lai
  VN_66: [12.6667, 108.0500], // Dak Lak
  VN_68: [11.9404, 108.4583], // Lam Dong
  VN_75: [10.9574, 106.8427], // Dong Nai
  VN_80: [11.3352, 106.1099], // Tay Ninh
  VN_82: [10.4938, 105.6882], // Dong Thap
  VN_86: [10.2537, 105.9722], // Vinh Long
  VN_91: [10.5216, 105.1259], // An Giang
  VN_92: [10.0452, 105.7469], // Can Tho
  VN_96: [9.1768, 105.1524], // Ca Mau
}

function validCoordPair(rawLat, rawLng) {
  if (rawLat == null || rawLng == null || rawLat === '' || rawLng === '') return null
  const lat = Number(rawLat)
  const lng = Number(rawLng)
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null
  if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return null
  if (lat === 0 && lng === 0) return null
  return [lat, lng]
}

function parseCoordsFromGoogleMapUrl(url) {
  if (typeof url !== 'string' || !url.trim()) return null
  const atMatch = /@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/.exec(url)
  if (atMatch) return validCoordPair(atMatch[1], atMatch[2])
  const queryMatch = /[?&]query=(-?\d+(?:\.\d+)?)(?:,|%2C)(-?\d+(?:\.\d+)?)/i.exec(url)
  if (queryMatch) return validCoordPair(queryMatch[1], queryMatch[2])
  return null
}

function hashJitter(key) {
  const str = String(key || 'stop')
  let hash = 0
  for (let i = 0; i < str.length; i += 1) {
    hash = (hash * 31 + str.charCodeAt(i)) | 0
  }
  const latOffset = ((hash % 17) - 8) * 0.0012
  const lngOffset = (((hash >> 4) % 17) - 8) * 0.0014
  return [latOffset, lngOffset]
}

/**
 * Resolve map coordinates for an itinerary stop.
 * Returns { lat, lng, approximate } or null if no destination fallback applies.
 */
export function resolvePlaceCoords(placeId, place, activity, destinationId) {
  const direct =
    validCoordPair(place?.latitude ?? place?.lat, place?.longitude ?? place?.lng) ||
    validCoordPair(activity?.latitude ?? activity?.lat, activity?.longitude ?? activity?.lng)
  if (direct) {
    return { lat: direct[0], lng: direct[1], approximate: false }
  }

  const normalizedId = String(placeId || activity?.placeId || place?.id || '')
    .trim()
    .toUpperCase()
  const curated = CURATED_PLACE_COORDS[normalizedId]
  if (curated) {
    return { lat: curated[0], lng: curated[1], approximate: false }
  }

  const fromUrl = parseCoordsFromGoogleMapUrl(place?.googlemapid)
  if (fromUrl) {
    return { lat: fromUrl[0], lng: fromUrl[1], approximate: false }
  }

  const destKey = String(destinationId || place?.destinationId || '')
    .trim()
    .toUpperCase()
    .replace(/\s+/g, '_')
  const center = DESTINATION_CENTERS[destKey]
  if (!center) return null

  const [dLat, dLng] = hashJitter(normalizedId || activity?.activityId || place?.name)
  return {
    lat: Number((center[0] + dLat).toFixed(5)),
    lng: Number((center[1] + dLng).toFixed(5)),
    approximate: true,
  }
}
