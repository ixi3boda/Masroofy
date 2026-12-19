import { followDevHost } from '@/utils/apiUrl';

const CONFIGURED = 'http://192.168.1.35:8080/api/v1';

describe('followDevHost', () => {
  it('moves a Wi-Fi IP to the PC’s current one, keeping port and path', () => {
    expect(followDevHost(CONFIGURED, '192.168.1.40:8081')).toBe('http://192.168.1.40:8080/api/v1');
    expect(followDevHost('http://10.0.0.5:9000', '172.20.1.7:8081')).toBe('http://172.20.1.7:9000');
  });

  it('keeps the configured URL when there is no Metro host or it is not a Wi-Fi IP', () => {
    expect(followDevHost(CONFIGURED, undefined)).toBe(CONFIGURED);
    expect(followDevHost(CONFIGURED, 'localhost:8081')).toBe(CONFIGURED);
    expect(followDevHost(CONFIGURED, 'abc-anonymous-8081.exp.direct')).toBe(CONFIGURED);
    expect(followDevHost(CONFIGURED, '10.0.2.2:8081')).toBe(CONFIGURED);
  });

  it('never replaces localhost, the emulator alias or a domain', () => {
    for (const url of ['http://localhost:8080/api/v1', 'http://10.0.2.2:8080/api/v1', 'https://api.masroofy.app/api/v1']) {
      expect(followDevHost(url, '192.168.1.40:8081')).toBe(url);
    }
  });
});
