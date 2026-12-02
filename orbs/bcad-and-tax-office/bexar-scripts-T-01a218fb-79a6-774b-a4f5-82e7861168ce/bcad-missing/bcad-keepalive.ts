import { existsSync } from 'node:fs'
import type { PluginAPI } from '@ampcode/plugin'

export const description =
	'Keeps this orb awake while the BCAD missing-account probe and capture run (until /home/user/workspace/bcad-missing/DONE or STOPPED exists).'

const DIR = '/home/user/workspace/bcad-missing'
const finished = () => existsSync(`${DIR}/DONE`) || existsSync(`${DIR}/STOPPED`)

export default async function (amp: PluginAPI) {
	if (finished()) return
	const lease = await amp.system.executor.keepAlive()
	amp.logger.log('bcad-keepalive: holding orb keep-alive lease')
	const timer = setInterval(() => {
		if (finished()) {
			lease.unsubscribe()
			clearInterval(timer)
			amp.logger.log('bcad-keepalive: run finished, lease released')
		}
	}, 60_000)
	amp.onDispose(() => {
		clearInterval(timer)
		lease.unsubscribe()
	})
}
