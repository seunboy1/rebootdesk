import Head from 'next/head'
import '../styles/globals.css'

export default function App({ Component, pageProps }) {
  return (
    <>
      {/* viewport-fit=cover lets the bottom bar reach the iPhone's rounded edge; the bar pads itself above the home line */}
      <Head><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" /></Head>
      <Component {...pageProps} />
    </>
  )
}
