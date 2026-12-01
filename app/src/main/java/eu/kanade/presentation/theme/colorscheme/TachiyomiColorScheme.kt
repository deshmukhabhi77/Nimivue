// Modified for Nimivue by Dhiyugata Systems (under Swaraj Enterprises).

package eu.kanade.presentation.theme.colorscheme

import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color

/**
 * Nimivue AMOLED default palette: cinematic neutrals, violet actions,
 * warm orange unread indicators, and green download indicators.
 */
internal object TachiyomiColorScheme : BaseColorScheme() {

    override val darkScheme = darkColorScheme(
        primary = Color(0xFFC7B4FF),
        onPrimary = Color(0xFF251154),
        primaryContainer = Color(0xFF4B327C),
        onPrimaryContainer = Color(0xFFF0E7FF),
        inversePrimary = Color(0xFF6445A6),
        secondary = Color(0xFFFFBB85), // Unread badge
        onSecondary = Color(0xFF442300), // Unread badge text
        secondaryContainer = Color(0xFF422C65), // Navigation bar selector pill & pro
        onSecondaryContainer = Color(0xFFF0E7FF), // Navigation bar selector icon
        tertiary = Color(0xFF7ADC77), // Downloaded badge
        onTertiary = Color(0xFF003909), // Downloaded badge text
        tertiaryContainer = Color(0xFF005312),
        onTertiaryContainer = Color(0xFF95F990),
        background = Color(0xFF08080A),
        onBackground = Color(0xFFF5F2FA),
        surface = Color(0xFF08080A),
        onSurface = Color(0xFFF5F2FA),
        surfaceVariant = Color(0xFF17151E), // Navigation bar background (ThemePrefWidget)
        onSurfaceVariant = Color(0xFFCDC5D5),
        surfaceTint = Color(0xFFC7B4FF),
        inverseSurface = Color(0xFFF5F2FA),
        inverseOnSurface = Color(0xFF1A1523),
        error = Color(0xFFFFB4AB),
        onError = Color(0xFF690005),
        errorContainer = Color(0xFF93000A),
        onErrorContainer = Color(0xFFFFDAD6),
        outline = Color(0xFF9B91A7),
        outlineVariant = Color(0xFF393240),
        surfaceContainerLowest = Color(0xFF070709),
        surfaceContainerLow = Color(0xFF101014),
        surfaceContainer = Color(0xFF17151E), // Navigation bar background
        surfaceContainerHigh = Color(0xFF211D29),
        surfaceContainerHighest = Color(0xFF2B2635),
    )

    override val lightScheme = lightColorScheme(
        primary = Color(0xFF6242A0),
        onPrimary = Color(0xFFFFFFFF),
        primaryContainer = Color(0xFFE9DDFF),
        onPrimaryContainer = Color(0xFF261152),
        inversePrimary = Color(0xFFC7B4FF),
        secondary = Color(0xFF934B0B), // Unread badge
        onSecondary = Color(0xFFFFFFFF), // Unread badge text
        secondaryContainer = Color(0xFFE9DDFF), // Navigation bar selector pill & progress indicator (remaining)
        onSecondaryContainer = Color(0xFF291450), // Navigation bar selector icon
        tertiary = Color(0xFF006E1B), // Downloaded badge
        onTertiary = Color(0xFFFFFFFF), // Downloaded badge text
        tertiaryContainer = Color(0xFF95F990),
        onTertiaryContainer = Color(0xFF002203),
        background = Color(0xFFFFFBFF),
        onBackground = Color(0xFF211A29),
        surface = Color(0xFFFFFBFF),
        onSurface = Color(0xFF211A29),
        surfaceVariant = Color(0xFFF0EAF5), // Navigation bar background (ThemePrefWidget)
        onSurfaceVariant = Color(0xFF514758),
        surfaceTint = Color(0xFF6242A0),
        inverseSurface = Color(0xFF332B3A),
        inverseOnSurface = Color(0xFFF9EFFB),
        error = Color(0xFFBA1A1A),
        onError = Color(0xFFFFFFFF),
        errorContainer = Color(0xFFFFDAD6),
        onErrorContainer = Color(0xFF410002),
        outline = Color(0xFF817588),
        outlineVariant = Color(0xFFD0C4D6),
        surfaceContainerLowest = Color(0xFFF9F5FC),
        surfaceContainerLow = Color(0xFFF6F0FA),
        surfaceContainer = Color(0xFFF0EAF5), // Navigation bar background
        surfaceContainerHigh = Color(0xFFECE5F0),
        surfaceContainerHighest = Color(0xFFE5DDED),
    )
}
