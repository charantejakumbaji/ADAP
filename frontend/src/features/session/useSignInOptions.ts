import { useEffect, useState } from "react"
import { api, errorMessage, type AuthConfig } from "@/api/client"
import { useAuth } from "./AuthProvider"

export function useSignInOptions() {
  const { signIn } = useAuth()
  const [config, setConfig] = useState<AuthConfig>()
  const [configError, setConfigError] = useState("")
  const [demoError, setDemoError] = useState("")
  const [demoPending, setDemoPending] = useState(false)

  function loadOptions() {
    setConfigError("")
    api.config().then(setConfig).catch(error => setConfigError(errorMessage(error)))
  }

  useEffect(loadOptions, [])

  async function tryDemo() {
    setDemoError("")
    setDemoPending(true)
    try {
      signIn(await api.demo())
    } catch (error) {
      setDemoError(errorMessage(error))
      setDemoPending(false)
    }
  }

  return { config, configError, loadOptions, tryDemo, demoError, demoPending }
}
