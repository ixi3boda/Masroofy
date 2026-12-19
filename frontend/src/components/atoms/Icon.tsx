import React, { memo } from 'react';
import { StyleProp, StyleSheet, View, ViewStyle } from 'react-native';
// One module per icon: the package root would bundle every Lucide icon (~1,700), since Metro does not tree-shake.
import ArrowLeftRight from 'lucide-react-native/icons/arrow-left-right';
import AudioLines from 'lucide-react-native/icons/audio-lines';
import BadgeDollarSign from 'lucide-react-native/icons/badge-dollar-sign';
import Bell from 'lucide-react-native/icons/bell';
import Bike from 'lucide-react-native/icons/bike';
import Building2 from 'lucide-react-native/icons/building-2';
import Calendar from 'lucide-react-native/icons/calendar';
import CalendarCheck from 'lucide-react-native/icons/calendar-check';
import Camera from 'lucide-react-native/icons/camera';
import ChartColumn from 'lucide-react-native/icons/chart-column';
import ChartLine from 'lucide-react-native/icons/chart-line';
import Check from 'lucide-react-native/icons/check';
import ChevronDown from 'lucide-react-native/icons/chevron-down';
import ChevronLeft from 'lucide-react-native/icons/chevron-left';
import ChevronRight from 'lucide-react-native/icons/chevron-right';
import Circle from 'lucide-react-native/icons/circle';
import CircleAlert from 'lucide-react-native/icons/circle-alert';
import CircleCheck from 'lucide-react-native/icons/circle-check';
import CircleUserRound from 'lucide-react-native/icons/circle-user-round';
import Clapperboard from 'lucide-react-native/icons/clapperboard';
import CloudOff from 'lucide-react-native/icons/cloud-off';
import CopyCheck from 'lucide-react-native/icons/copy-check';
import Ellipsis from 'lucide-react-native/icons/ellipsis';
import FileCheck from 'lucide-react-native/icons/file-check';
import FileWarning from 'lucide-react-native/icons/file-warning';
import Globe from 'lucide-react-native/icons/globe';
import HeartPulse from 'lucide-react-native/icons/heart-pulse';
import House from 'lucide-react-native/icons/house';
import Info from 'lucide-react-native/icons/info';
import Landmark from 'lucide-react-native/icons/landmark';
import Laptop from 'lucide-react-native/icons/laptop';
import Link from 'lucide-react-native/icons/link';
import LockKeyhole from 'lucide-react-native/icons/lock-keyhole';
import Mail from 'lucide-react-native/icons/mail';
import MailCheck from 'lucide-react-native/icons/mail-check';
import MessageSquareText from 'lucide-react-native/icons/message-square-text';
import MessageSquareWarning from 'lucide-react-native/icons/message-square-warning';
import Mic from 'lucide-react-native/icons/mic';
import MicOff from 'lucide-react-native/icons/mic-off';
import Pencil from 'lucide-react-native/icons/pencil';
import PiggyBank from 'lucide-react-native/icons/piggy-bank';
import Plus from 'lucide-react-native/icons/plus';
import Receipt from 'lucide-react-native/icons/receipt';
import RefreshCw from 'lucide-react-native/icons/refresh-cw';
import ScanLine from 'lucide-react-native/icons/scan-line';
import ScanText from 'lucide-react-native/icons/scan-text';
import Search from 'lucide-react-native/icons/search';
import SearchX from 'lucide-react-native/icons/search-x';
import Settings from 'lucide-react-native/icons/settings';
import ShieldCheck from 'lucide-react-native/icons/shield-check';
import ShoppingBag from 'lucide-react-native/icons/shopping-bag';
import ShoppingCart from 'lucide-react-native/icons/shopping-cart';
import Sparkles from 'lucide-react-native/icons/sparkles';
import Trash2 from 'lucide-react-native/icons/trash-2';
import TrendingDown from 'lucide-react-native/icons/trending-down';
import TrendingUp from 'lucide-react-native/icons/trending-up';
import TriangleAlert from 'lucide-react-native/icons/triangle-alert';
import Utensils from 'lucide-react-native/icons/utensils';
import Wallet from 'lucide-react-native/icons/wallet';
import WifiOff from 'lucide-react-native/icons/wifi-off';
import type { LucideIcon } from 'lucide-react-native';
import { colors } from '@theme/index';

const ICONS = {
  wallet: Wallet,
  'chevron-left': ChevronLeft,
  mail: Mail,
  'mail-check': MailCheck,
  'lock-keyhole': LockKeyhole,
  'shield-check': ShieldCheck,
  info: Info,
  circle: Circle,
  'circle-check': CircleCheck,
  'triangle-alert': TriangleAlert,
  user: CircleUserRound,
  bell: Bell,
  'piggy-bank': PiggyBank,
  'chart-column': ChartColumn,
  'trending-up': TrendingUp,
  landmark: Landmark,
  salary: BadgeDollarSign,
  plus: Plus,
  sms: MessageSquareText,
  scan: ScanLine,
  mic: Mic,
  'mic-off': MicOff,
  'audio-lines': AudioLines,
  home: House,
  settings: Settings,
  groceries: ShoppingCart,
  transport: Bike,
  bills: Receipt,
  rent: Building2,
  dining: Utensils,
  health: HeartPulse,
  shopping: ShoppingBag,
  entertainment: Clapperboard,
  other: Ellipsis,
  check: Check,
  'chevron-down': ChevronDown,
  'circle-alert': CircleAlert,
  search: Search,
  'search-x': SearchX,
  link: Link,
  pencil: Pencil,
  'chevron-right': ChevronRight,
  'trending-down': TrendingDown,
  'cloud-off': CloudOff,
  'wifi-off': WifiOff,
  'file-warning': FileWarning,
  'file-check': FileCheck,
  calendar: Calendar,
  'calendar-check': CalendarCheck,
  'message-warning': MessageSquareWarning,
  laptop: Laptop,
  camera: Camera,
  transfer: ArrowLeftRight,
  globe: Globe,
  'copy-check': CopyCheck,
  'scan-text': ScanText,
  'chart-line': ChartLine,
  'refresh-cw': RefreshCw,
  sparkles: Sparkles,
  trash: Trash2,
} satisfies Record<string, LucideIcon>;

export type IconName = keyof typeof ICONS;

export interface IconProps {
  name: IconName;
  size?: number;
  color?: string;
  strokeWidth?: number;
  /** Shows a small notification dot on the top-right corner. */
  dot?: boolean;
  style?: StyleProp<ViewStyle>;
}

const Icon: React.FC<IconProps> = ({
  name,
  size = 24,
  color = colors.text.primary,
  strokeWidth = 2,
  dot = false,
  style,
}) => {
  const LucideIcon = ICONS[name];

  if (!dot) {
    return <LucideIcon size={size} color={color} strokeWidth={strokeWidth} style={style} />;
  }

  const dotSize = Math.max(6, Math.round(size * 0.35));
  return (
    <View style={style}>
      <LucideIcon size={size} color={color} strokeWidth={strokeWidth} />
      <View
        style={[
          styles.dot,
          {
            width: dotSize,
            height: dotSize,
            borderRadius: dotSize / 2,
            top: -dotSize / 4,
            right: -dotSize / 4,
          },
        ]}
      />
    </View>
  );
};

const styles = StyleSheet.create({
  dot: {
    position: 'absolute',
    backgroundColor: colors.danger,
    borderWidth: 1.5,
    borderColor: colors.surface,
  },
});

export default memo(Icon);
