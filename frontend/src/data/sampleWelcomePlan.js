import { setSelectedPlan } from '../services/planSelection.js'

const REQUEST_KEY = 'tpva-trip-request'
const AI_PLAN_KEY = 'tpva-ai-plan'

export const SAMPLE_WELCOME_REQUEST = {
  tripId: 'sample-hue-2d',
  tripName: 'Huế · 2 days (Sample)',
  departureLocation: 'Hồ Chí Minh',
  destination: 'Huế',
  startDate: '2026-12-20',
  endDate: '2026-12-21',
  durationDays: 2,
  travelers: { count: 2 },
  budget: { amountVnd: 5000000, scope: 'group' },
  interests: ['culture', 'food'],
  additionalRequirements: 'Balanced pace · Sample pre-generated itinerary',
}

export const SAMPLE_WELCOME_PLACES_BY_ID = {
  HOTEL_H_EMM_DELUXE: {
    id: 'HOTEL_H_EMM_DELUXE',
    name: 'EMM Hotel Hue',
    category: 'accommodation',
    latitude: 16.460824,
    longitude: 107.591576,
    address: '15 Ly Thuong Kiet, Hue',
    intro: 'Central boutique hotel in Hue within easy reach of the Perfume River and citadel.',
  },
  ATTR_H_01: {
    id: 'ATTR_H_01',
    name: 'Tomb of Khai Dinh',
    category: 'attraction',
    latitude: 16.3990174,
    longitude: 107.5903393,
    address: 'Nui Chau Chu, Thuy Xuan Ward, Hue',
    intro: 'Royal Nguyen dynasty mausoleum blending traditional Vietnamese and European motifs.',
  },
  REST_H_01: {
    id: 'REST_H_01',
    name: 'O Le Hue Rice Cakes',
    category: 'restaurant',
    latitude: 16.4608181,
    longitude: 107.5594911,
    address: '9/17, alley 104 Kim Long, Hue',
    intro: 'Local Kim Long eatery known for freshly steamed banh beo, banh nam, and banh loc.',
  },
  ATTR_H_02: {
    id: 'ATTR_H_02',
    name: 'An Dinh Palace',
    category: 'attraction',
    latitude: 16.4566343,
    longitude: 107.5983094,
    address: '97 Phan Dinh Phung, Hue',
    intro: 'Early 20th-century royal residence featuring restored murals and neoclassical architecture.',
  },
  REST_H_02: {
    id: 'REST_H_02',
    name: 'Huyen Anh Steamed Rice Rolls and Grilled Pork Noodles',
    category: 'restaurant',
    latitude: 16.458896,
    longitude: 107.562959,
    address: '50 Kim Long, Hue',
    intro: 'Long-standing Kim Long spot serving Hue-style banh uot and charcoal-grilled pork.',
  },
  ATTR_H_04: {
    id: 'ATTR_H_04',
    name: 'Ben Xua Vy Da',
    category: 'attraction',
    latitude: 16.4770521,
    longitude: 107.5948485,
    address: 'alley 73 Nguyen Sinh Cung, Vy Da, Hue',
    intro: 'Quiet riverside garden spot in Vy Da for afternoon tea and Perfume River views.',
  },
}

export const SAMPLE_WELCOME_PLAN = {
  id: 'sample-hue-imperial-2d',
  title: 'Hue Imperial Culture & Riverfront',
  status: 'FEASIBLE',
  recommended: true,
  rank: 1,
  summary: 'Balanced 2-day cultural and culinary route across Hue.',
  fit: [
    'Fits 5,000,000 VND group budget with verified costs',
    'Balanced 2-day pace across Kim Long, Thuy Xuan, and Vy Da',
  ],
  notFit: [],
  accommodation: {
    placeId: 'HOTEL_H_EMM_DELUXE',
    name: 'EMM Hotel Hue',
    nights: 1,
    rooms: 1,
    estimatedCostVnd: 1200000,
  },
  transport: {
    mode: 'Flight / Train',
    estimatedCostVnd: 1200000,
    roundTripCostVnd: 1200000,
  },
  cost: {
    projectedCostVnd: 3200000,
    isMinimumEstimate: true,
    uncountedCategories: ['Local transport in the destination'],
    items: [
      { category: 'accommodation', name: 'EMM Hotel Hue', amountVnd: 1200000, status: 'KNOWN' },
      { category: 'transport', name: 'Intercity travel estimate', amountVnd: 1200000, status: 'ESTIMATED' },
      { category: 'dining', name: 'O Le Hue Rice Cakes', amountVnd: 100000, status: 'KNOWN' },
      { category: 'dining', name: 'Huyen Anh Steamed Rice Rolls and Grilled Pork Noodles', amountVnd: 200000, status: 'KNOWN' },
      { category: 'attraction', name: 'Tomb of Khai Dinh', amountVnd: 300000, status: 'KNOWN' },
      { category: 'attraction', name: 'An Dinh Palace', amountVnd: 100000, status: 'KNOWN' },
      { category: 'attraction', name: 'Ben Xua Vy Da', amountVnd: 100000, status: 'KNOWN' },
    ],
  },
  days: [
    {
      dayNumber: 1,
      date: '2026-12-20',
      theme: 'Royal heritage & Kim Long dining',
      activities: [
        {
          id: 'sample-d1-a1',
          placeId: 'ATTR_H_01',
          name: 'Tomb of Khai Dinh',
          category: 'attraction',
          startTime: '08:30',
          endTime: '11:00',
          estimatedCostVnd: 300000,
          costStatus: 'KNOWN',
        },
        {
          id: 'sample-d1-a2',
          placeId: 'REST_H_01',
          name: 'O Le Hue Rice Cakes',
          category: 'restaurant',
          startTime: '11:45',
          endTime: '13:00',
          estimatedCostVnd: 100000,
          costStatus: 'KNOWN',
        },
        {
          id: 'sample-d1-a3',
          placeId: 'HOTEL_H_EMM_DELUXE',
          name: 'EMM Hotel Hue',
          category: 'accommodation',
          startTime: '14:00',
          endTime: '17:00',
          estimatedCostVnd: 1200000,
          costStatus: 'KNOWN',
        },
      ],
    },
    {
      dayNumber: 2,
      date: '2026-12-21',
      theme: 'Palace architecture & Vy Da riverfront',
      activities: [
        {
          id: 'sample-d2-a1',
          placeId: 'ATTR_H_02',
          name: 'An Dinh Palace',
          category: 'attraction',
          startTime: '08:30',
          endTime: '10:30',
          estimatedCostVnd: 100000,
          costStatus: 'KNOWN',
        },
        {
          id: 'sample-d2-a2',
          placeId: 'REST_H_02',
          name: 'Huyen Anh Steamed Rice Rolls and Grilled Pork Noodles',
          category: 'restaurant',
          startTime: '11:30',
          endTime: '13:00',
          estimatedCostVnd: 200000,
          costStatus: 'KNOWN',
        },
        {
          id: 'sample-d2-a3',
          placeId: 'ATTR_H_04',
          name: 'Ben Xua Vy Da',
          category: 'attraction',
          startTime: '14:00',
          endTime: '16:00',
          estimatedCostVnd: 100000,
          costStatus: 'KNOWN',
        },
      ],
    },
  ],
  evaluation: {
    status: 'FEASIBLE',
    components: {
      cost: { status: 'FEASIBLE', reasons: [] },
      schedule: { status: 'FEASIBLE', reasons: [] },
      travel: { status: 'FEASIBLE', reasons: [] },
    },
  },
}

export function openSampleWelcomeItinerary() {
  try {
    window.sessionStorage?.setItem(REQUEST_KEY, JSON.stringify(SAMPLE_WELCOME_REQUEST))
    window.sessionStorage?.setItem(
      AI_PLAN_KEY,
      JSON.stringify({
        plans: [SAMPLE_WELCOME_PLAN],
        placesById: SAMPLE_WELCOME_PLACES_BY_ID,
      })
    )
  } catch {}
  setSelectedPlan(SAMPLE_WELCOME_PLAN)
}
