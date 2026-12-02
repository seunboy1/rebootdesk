import { useEffect } from 'react'
import Head from 'next/head'
import '../styles/globals.css'

export default function App({ Component, pageProps }) {
  // keeps a copy of the pages on the phone, so RebootDesk still opens with no signal (public/sw.js)
  useEffect(() => {
    if ('serviceWorker' in navigator && location.hostname !== 'localhost') navigator.serviceWorker.register('/sw.js').catch(() => {})
  }, [])
  return (
    <>
      {/* viewport-fit=cover lets the bottom bar reach the iPhone's rounded edge; the bar pads itself above the home line */}
      <Head><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" /></Head>
      <Component {...pageProps} />
    </>
  )
}
