/** 10.x, 172.16–31.x and 192.168.x: an address on the local network, e.g. the PC's Wi-Fi IP. */
const PRIVATE_IPV4 = /^(10\.\d{1,3}|172\.(1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}$/;
/** The Android emulator's alias for the PC: it is not a Wi-Fi IP and must stay as it is. */
const EMULATOR_HOST = '10.0.2.2';

const isLanAddress = (host: string) => host !== EMULATOR_HOST && PRIVATE_IPV4.test(host);

/**
 * The API URL with its host replaced by the PC's current Wi-Fi IP, in development.
 *
 * `devHostUri` is where the app loaded its code from (Metro, e.g. `192.168.1.40:8081`), which is the same PC
 * that runs the backend. The router can give that PC a new IP at any time; following Metro keeps the app on the
 * PC's current one with no edit of `.env.local`. Only a configured LAN IP is replaced, and only by another one:
 * `localhost` (web, `adb reverse`), `10.0.2.2` (emulator), a tunnel and a real domain stay as configured.
 */
export const followDevHost = (configuredUrl: string, devHostUri: string | undefined): string => {
  const devHost = devHostUri?.split(':')[0];
  if (!devHost || !isLanAddress(devHost)) return configuredUrl;
  const url = configuredUrl.match(/^(https?:\/\/)([^/:]+)(.*)$/);
  if (!url || !isLanAddress(url[2])) return configuredUrl;
  return `${url[1]}${devHost}${url[3]}`;
};
