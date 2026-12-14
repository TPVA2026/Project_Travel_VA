import { setSelectedPlan } from '../services/planSelection.js'
import { getPipelineIdentity, resetPipelineSession } from '../services/pipelineSession.js'

const REQUEST_KEY = 'tpva-travel-request'
const AI_PLAN_KEY = 'tpva-ai-plan'
const GENERATION_ID_KEY = 'tpva-generation-id'

export const SAMPLE_WELCOME_REQUEST = {
  tripId: 'sample-hue-2d',
  tripName: 'Huế · 2 days (Sample)',
  travelPeriod: {
    startDate: '2026-12-20',
    endDate: '2026-12-21',
  },
  durationDays: 2,
  departureLocation: 'Hồ Chí Minh',
  travelers: { count: 2, characteristics: [] },
  budget: { amount: 5000000, currency: 'VND', scope: 'group' },
  limits: null,
  preferences: {
    destination: 'Huế',
    transportation: [],
    interests: [
      { type: 'culture', priority: null },
      { type: 'sightseeing', priority: null },
    ],
    dining: null,
    mustVisitLocations: [],
  },
  additionalRequirements: 'Trip pace: Balanced',
}

export const SAMPLE_WELCOME_PLACES_BY_ID = {
  HOTEL_H_EMM_DELUXE: {
    id: 'HOTEL_H_EMM_DELUXE',
    name: 'EMM Hotel Hue',
    type: 'accommodation',
    category: 'accommodation',
    latitude: 16.460824,
    longitude: 107.591576,
    address: '15 Ly Thuong Kiet, Hue',
    pricePerRoomNightVnd: 1200000,
    costStatus: 'KNOWN',
    intro: 'Central boutique hotel in Hue within easy reach of the Perfume River and citadel.',
  },
  ATTR_H_01: {
    id: 'ATTR_H_01',
    name: 'Tomb of Khai Dinh',
    type: 'sightseeing',
    category: 'attraction',
    latitude: 16.3990174,
    longitude: 107.5903393,
    address: 'Nui Chau Chu, Thuy Xuan Ward, Hue',
    priceVnd: 150000,
    costStatus: 'KNOWN',
    intro: 'Royal Nguyen dynasty mausoleum blending traditional Vietnamese and European motifs.',
  },
  REST_H_01: {
    id: 'REST_H_01',
    name: 'O Le Hue Rice Cakes',
    type: 'dining',
    category: 'restaurant',
    latitude: 16.4608181,
    longitude: 107.5594911,
    address: '9/17, alley 104 Kim Long, Hue',
    priceVnd: 50000,
    costStatus: 'KNOWN',
    intro: 'Local Kim Long eatery known for freshly steamed banh beo, banh nam, and banh loc.',
  },
  ATTR_H_02: {
    id: 'ATTR_H_02',
    name: 'An Dinh Palace',
    type: 'sightseeing',
    category: 'attraction',
    latitude: 16.4566343,
    longitude: 107.5983094,
    address: '97 Phan Dinh Phung, Hue',
    priceVnd: 50000,
    costStatus: 'KNOWN',
    intro: 'Early 20th-century royal residence featuring restored murals and neoclassical architecture.',
  },
  REST_H_02: {
    id: 'REST_H_02',
    name: 'Huyen Anh Steamed Rice Rolls and Grilled Pork Noodles',
    type: 'dining',
    category: 'restaurant',
    latitude: 16.458896,
    longitude: 107.562959,
    address: '50 Kim Long, Hue',
    priceVnd: 100000,
    costStatus: 'KNOWN',
    intro: 'Long-standing Kim Long spot serving Hue-style banh uot and charcoal-grilled pork.',
  },
  ATTR_H_04: {
    id: 'ATTR_H_04',
    name: 'Ben Xua Vy Da',
    type: 'sightseeing',
    category: 'attraction',
    latitude: 16.4770521,
    longitude: 107.5948485,
    address: 'alley 73 Nguyen Sinh Cung, Vy Da, Hue',
    priceVnd: 50000,
    costStatus: 'KNOWN',
    intro: 'Quiet riverside garden spot in Vy Da for afternoon tea and Perfume River views.',
  },
}

const SAMPLE_COST_EVALUATION = {
  status: 'FEASIBLE',
  budget: 5000000,
  known_total: 2000000,
  remaining_budget: 1800000,
  missing_costs: [],
  minimumEstimate: true,
  minimumEstimateReasons: [
    { message: 'Intercity travel uses reference fares; confirm exact ticket prices before booking.' },
  ],
  uncountedCosts: [{ name: 'Local transport in the destination' }],
  breakdown: {
    accommodation: 1200000,
    transport: 1200000,
    dining: 300000,
    activities: 500000,
  },
  projection: {
    currency: 'VND',
    totalVnd: 3200000,
    subtotalVnd: 3200000,
    uncovered: [],
    assumptions: ['1 room × 1 night at EMM Hotel Hue; tickets and meals for 2 travelers.'],
    items: [
      { category: 'accommodation', name: 'EMM Hotel Hue', amountVnd: 1200000, status: 'KNOWN', travelers: 2 },
      { category: 'transport', name: 'Intercity travel estimate', amountVnd: 1200000, status: 'ESTIMATED', travelers: 2 },
      { category: 'dining', name: 'O Le Hue Rice Cakes', amountVnd: 100000, status: 'KNOWN', travelers: 2 },
      { category: 'dining', name: 'Huyen Anh Steamed Rice Rolls and Grilled Pork Noodles', amountVnd: 200000, status: 'KNOWN', travelers: 2 },
      { category: 'activities', name: 'Tomb of Khai Dinh', amountVnd: 300000, status: 'KNOWN', travelers: 2 },
      { category: 'activities', name: 'An Dinh Palace', amountVnd: 100000, status: 'KNOWN', travelers: 2 },
      { category: 'activities', name: 'Ben Xua Vy Da', amountVnd: 100000, status: 'KNOWN', travelers: 2 },
    ],
  },
  reasons: [],
}

export const SAMPLE_WELCOME_PLAN = {
  id: 'sample-hue-imperial-2d',
  planId: 'sample-hue-imperial-2d',
  title: 'Hue Imperial Culture & Riverfront',
  destinationId: 'H',
  destination: 'Huế',
  hotelId: 'HOTEL_H_EMM_DELUXE',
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
  costs: {
    accommodation: 1200000,
    transport: 1200000,
    dining: 300000,
    activities: 500000,
  },
  request: SAMPLE_WELCOME_REQUEST,
  days: [
    {
      dayNumber: 1,
      date: '2026-12-20',
      theme: 'Royal heritage & Kim Long dining',
      activities: [
        {
          activityId: 'ATTR_H_01',
          placeId: 'ATTR_H_01',
          name: 'Tomb of Khai Dinh',
          type: 'sightseeing',
          startTime: '08:30',
          endTime: '11:00',
          estimatedCostVnd: 300000,
          costStatus: 'KNOWN',
        },
        {
          activityId: 'REST_H_01',
          placeId: 'REST_H_01',
          name: 'O Le Hue Rice Cakes',
          type: 'dining',
          startTime: '11:45',
          endTime: '13:00',
          estimatedCostVnd: 100000,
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
          activityId: 'ATTR_H_02',
          placeId: 'ATTR_H_02',
          name: 'An Dinh Palace',
          type: 'sightseeing',
          startTime: '08:30',
          endTime: '10:30',
          estimatedCostVnd: 100000,
          costStatus: 'KNOWN',
        },
        {
          activityId: 'REST_H_02',
          placeId: 'REST_H_02',
          name: 'Huyen Anh Steamed Rice Rolls and Grilled Pork Noodles',
          type: 'dining',
          startTime: '11:30',
          endTime: '13:00',
          estimatedCostVnd: 200000,
          costStatus: 'KNOWN',
        },
        {
          activityId: 'ATTR_H_04',
          placeId: 'ATTR_H_04',
          name: 'Ben Xua Vy Da',
          type: 'sightseeing',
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
      cost: SAMPLE_COST_EVALUATION,
      schedule: { status: 'FEASIBLE', reasons: [] },
      travel: { status: 'FEASIBLE', reasons: [] },
    },
  },
}

export function openSampleWelcomeItinerary() {
  resetPipelineSession()
  try {
    window.sessionStorage?.removeItem(GENERATION_ID_KEY)
    const requestKey = JSON.stringify(SAMPLE_WELCOME_REQUEST)
    window.sessionStorage?.setItem(REQUEST_KEY, requestKey)
    const identity = getPipelineIdentity(SAMPLE_WELCOME_REQUEST)
    const pipeline = {
      pipelineStatus: 'COMPLETE',
      generator: 'sample',
      request: SAMPLE_WELCOME_REQUEST,
      candidates: [
        {
          planId: SAMPLE_WELCOME_PLAN.planId,
          status: 'FEASIBLE',
          plan: SAMPLE_WELCOME_PLAN,
          evaluation: SAMPLE_WELCOME_PLAN.evaluation,
          presentation: { display: 'MAIN', recommended: true, rank: 1 },
        },
      ],
      ranking: {
        ranked: [{ planId: SAMPLE_WELCOME_PLAN.planId, rank: 1, score: 0.85 }],
        unscored: [],
        excluded: [],
      },
      warnings: [],
    }
    window.sessionStorage?.setItem(
      AI_PLAN_KEY,
      JSON.stringify({
        requestKey,
        identity,
        pipeline,
        placesById: SAMPLE_WELCOME_PLACES_BY_ID,
      })
    )
  } catch {}
  setSelectedPlan(SAMPLE_WELCOME_PLAN)
}
