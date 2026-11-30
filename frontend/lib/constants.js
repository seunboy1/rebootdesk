export const DESKS = [
  'Central Information Desk', 'Lost and Found', 'Lagos Region', 'South West Region', 'South South Region',
  'Northern Region', 'Europe Region', 'United States and Canada Region', 'Australia Region', 'Online Information Desk',
]
export const FOLLOW_UPS = ['I will message them on WhatsApp', 'They will come back to the desk', 'No follow-up needed']
export const SESSIONS = ['Thursday Evening', 'Friday Morning', 'Friday Evening', 'Saturday Morning', 'Saturday Vigil', 'Sunday Service']

// Team-only addresses, set on Vercel so they stay out of the repository
export const LOST_FORM_URL = process.env.NEXT_PUBLIC_LOST_FORM_URL || ''
export const LOST_SHEET_URL = process.env.NEXT_PUBLIC_LOST_SHEET_URL || ''
