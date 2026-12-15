package eu.kanade.tachiyomi.data.updater

import android.Manifest
import android.annotation.SuppressLint
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.ForegroundInfo
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import eu.kanade.tachiyomi.R
import eu.kanade.tachiyomi.data.notification.Notifications
import kotlinx.coroutines.CancellationException
import java.io.File
import java.util.concurrent.TimeUnit

internal object NimivueBetaUpdateWork {
    const val DOWNLOAD_WORK = "nimivue-beta-update-download"
    const val KEY_VERSION = "version"
    const val KEY_PROGRESS = "progress"
    private const val CHECK_WORK = "nimivue-beta-update-check"
    private const val NOTIFICATION_AVAILABLE = 31201
    private const val NOTIFICATION_PROGRESS = 31202
    private const val NOTIFICATION_INSTALL = 31203
    private const val NOTIFICATION_ERROR = 31204

    private val network = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()

    fun schedule(context: Context) {
        if (!NimivueBetaUpdateClient.enabled) return
        val request = PeriodicWorkRequestBuilder<NimivueBetaUpdateCheckWorker>(12, TimeUnit.HOURS)
            .setConstraints(network)
            .setInitialDelay(5, TimeUnit.SECONDS)
            .build()
        WorkManager.getInstance(context).enqueueUniquePeriodicWork(
            CHECK_WORK,
            ExistingPeriodicWorkPolicy.KEEP,
            request,
        )
    }

    fun download(context: Context, versionCode: Int) {
        if (!NimivueBetaUpdateClient.enabled || versionCode < NimivueBetaUpdatePolicy.MIN_VERSION) return
        val request = OneTimeWorkRequestBuilder<NimivueBetaUpdateDownloadWorker>()
            .setConstraints(network)
            .setInputData(workDataOf(KEY_VERSION to versionCode))
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork(DOWNLOAD_WORK, ExistingWorkPolicy.KEEP, request)
        NotificationManagerCompat.from(context).cancel(NOTIFICATION_AVAILABLE)
        NotificationManagerCompat.from(context).cancel(NOTIFICATION_ERROR)
    }

    fun cancel(context: Context) {
        WorkManager.getInstance(context).cancelUniqueWork(DOWNLOAD_WORK)
        NotificationManagerCompat.from(context).cancel(NOTIFICATION_PROGRESS)
    }

    private fun builder(context: Context) = NotificationCompat.Builder(context, Notifications.CHANNEL_APP_UPDATE)
        .setSmallIcon(android.R.drawable.stat_sys_download_done)
        .setOnlyAlertOnce(true)

    @SuppressLint("MissingPermission")
    private fun post(context: Context, id: Int, builder: NotificationCompat.Builder): Boolean {
        val manager = NotificationManagerCompat.from(context)
        if (!manager.areNotificationsEnabled()) return false
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return false
        }
        manager.notify(id, builder.build())
        return true
    }

    private fun action(context: Context, action: String, version: Int): PendingIntent {
        val intent = Intent(context, NimivueBetaUpdateReceiver::class.java)
            .setAction(action)
            .putExtra(KEY_VERSION, version)
        return PendingIntent.getBroadcast(
            context,
            version,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
    }

    fun notifyAvailable(context: Context, update: NimivueBetaUpdate) {
        val prefs = context.getSharedPreferences("nimivue-beta-update", Context.MODE_PRIVATE)
        if (prefs.getInt("notified", -1) >= update.versionCode) return
        val pending = action(context, NimivueBetaUpdateReceiver.DOWNLOAD, update.versionCode)
        val notification = builder(context)
            .setContentTitle(context.getString(R.string.nimivue_beta_update_available))
            .setContentText(context.getString(R.string.nimivue_beta_update_version, update.versionCode))
            .setContentIntent(pending)
            .setAutoCancel(true)
            .addAction(
                android.R.drawable.stat_sys_download,
                context.getString(R.string.nimivue_beta_update_download),
                pending,
            )
        if (post(context, NOTIFICATION_AVAILABLE, notification)) {
            prefs.edit().putInt("notified", update.versionCode).apply()
        }
    }

    fun foreground(context: Context, progress: Int): ForegroundInfo {
        val cancel = action(context, NimivueBetaUpdateReceiver.CANCEL, -1)
        val notification = builder(context)
            .setContentTitle(context.getString(R.string.nimivue_beta_update_downloading))
            .setProgress(100, progress.coerceAtLeast(0), progress < 0)
            .setOngoing(true)
            .addAction(
                android.R.drawable.ic_menu_close_clear_cancel,
                context.getString(android.R.string.cancel),
                cancel,
            )
            .build()
        return ForegroundInfo(
            NOTIFICATION_PROGRESS,
            notification,
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
            } else {
                0
            },
        )
    }

    fun notifyReady(context: Context, update: NimivueBetaUpdate, file: File) {
        val pending = PendingIntent.getActivity(
            context,
            update.versionCode,
            NimivueBetaUpdateClient.installIntent(context, file),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val notification = builder(context)
            .setContentTitle(context.getString(R.string.nimivue_beta_update_ready))
            .setContentText(context.getString(R.string.nimivue_beta_update_version, update.versionCode))
            .setAutoCancel(true)
            .setContentIntent(pending)
            .addAction(
                android.R.drawable.stat_sys_download_done,
                context.getString(R.string.nimivue_beta_update_install),
                pending,
            )
        post(context, NOTIFICATION_INSTALL, notification)
    }

    fun notifyFailure(context: Context, version: Int) {
        val retry = action(context, NimivueBetaUpdateReceiver.DOWNLOAD, version)
        val notification = builder(context)
            .setContentTitle(context.getString(R.string.nimivue_beta_update_failed))
            .setContentIntent(retry)
            .setAutoCancel(true)
            .addAction(
                android.R.drawable.ic_popup_sync,
                context.getString(R.string.nimivue_releases_retry),
                retry,
            )
        post(context, NOTIFICATION_ERROR, notification)
    }
}

class NimivueBetaUpdateReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            DOWNLOAD -> NimivueBetaUpdateWork.download(
                context,
                intent.getIntExtra(NimivueBetaUpdateWork.KEY_VERSION, -1),
            )
            CANCEL -> NimivueBetaUpdateWork.cancel(context)
        }
    }

    companion object {
        internal const val DOWNLOAD = "com.dhiyugata.nimivue.beta.DOWNLOAD_UPDATE"
        internal const val CANCEL = "com.dhiyugata.nimivue.beta.CANCEL_UPDATE"
    }
}

class NimivueBetaUpdateCheckWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        if (!NimivueBetaUpdateClient.enabled) return Result.success()
        return try {
            NimivueBetaUpdateClient.findLatest(applicationContext)?.let {
                NimivueBetaUpdateWork.notifyAvailable(applicationContext, it)
            }
            Result.success()
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            if (runAttemptCount < 2) Result.retry() else Result.success()
        }
    }
}

class NimivueBetaUpdateDownloadWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun getForegroundInfo(): ForegroundInfo {
        return NimivueBetaUpdateWork.foreground(applicationContext, -1)
    }

    private suspend fun updateForeground(progress: Int): Boolean {
        return try {
            setForeground(NimivueBetaUpdateWork.foreground(applicationContext, progress))
            true
        } catch (e: CancellationException) {
            throw e
        } catch (_: IllegalStateException) {
            false
        } catch (_: SecurityException) {
            false
        }
    }

    override suspend fun doWork(): Result {
        val version = inputData.getInt(NimivueBetaUpdateWork.KEY_VERSION, -1)
        val resultData = workDataOf(NimivueBetaUpdateWork.KEY_VERSION to version)
        if (!NimivueBetaUpdateClient.enabled || version < NimivueBetaUpdatePolicy.MIN_VERSION) {
            return Result.failure(resultData)
        }
        return try {
            val update = checkNotNull(NimivueBetaUpdateClient.findVersion(applicationContext, version))
            var foregroundStarted = updateForeground(-1)
            val file = NimivueBetaUpdateClient.download(applicationContext, update) { progress ->
                setProgress(
                    workDataOf(
                        NimivueBetaUpdateWork.KEY_VERSION to version,
                        NimivueBetaUpdateWork.KEY_PROGRESS to progress,
                    ),
                )
                if (foregroundStarted) {
                    foregroundStarted = updateForeground(progress)
                }
            }
            NimivueBetaUpdateWork.notifyReady(applicationContext, update, file)
            Result.success(resultData)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            NimivueBetaUpdateWork.notifyFailure(applicationContext, version)
            Result.failure(resultData)
        }
    }
}
