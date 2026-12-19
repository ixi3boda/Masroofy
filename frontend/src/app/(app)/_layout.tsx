import { Stack } from 'expo-router';
import ComingSoonHost from '@components/organisms/ComingSoonHost';

export default function AppLayout() {
  return (
    <>
      <Stack screenOptions={{ headerShown: false }} />
      <ComingSoonHost />
    </>
  );
}
