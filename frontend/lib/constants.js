export const DESKS = [
  'Central Information Desk', 'Lost and Found', 'Lagos Region', 'South West Region', 'South South Region',
  'Northern Region', 'Europe Region', 'United States and Canada Region', 'Australia Region', 'Online Information Desk',
]
// How the answer gets back to the attendee
export const CONTACT_TAKEN = 'Contact details taken'
export const STANDBY = 'Attendee on standby or will return'
export const FOLLOW_UPS = [CONTACT_TAKEN, STANDBY]
export const SESSIONS = ['Thursday Evening', 'Friday Morning', 'Friday Evening', 'Saturday Morning', 'Saturday Vigil', 'Sunday Service']

// Team-only addresses, set on Vercel so they stay out of the repository
export const LOST_FORM_URL = process.env.NEXT_PUBLIC_LOST_FORM_URL || ''
export const LOST_SHEET_URL = process.env.NEXT_PUBLIC_LOST_SHEET_URL || ''
