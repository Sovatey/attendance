export const messages = {
  en: {
    title: 'Employee Attendance', subtitle: 'Choose an action to begin', checkIn: 'CHECK IN', checkOut: 'CHECK OUT',
    guide: 'Center your face in the frame', cancel: 'Cancel', working: 'Verifying…', success: 'Attendance recorded',
    retry: 'Try again', camera: 'Allow camera access to continue', login: 'Administrator sign in',
    blinkPrompt: 'Blink naturally', turnLeftPrompt: 'Turn your head slightly left', turnRightPrompt: 'Turn your head slightly right',
    errorTitle: 'Attendance could not be completed', errorFallback: 'Please try again. If this continues, contact the administrator.',
    errors: {
      liveness: 'The live-face check did not pass. Use the camera directly and try again.',
      faceMatch: 'Your face was not recognized. Ask the administrator to register your face, then try again.',
      oneFace: 'Make sure only one face is visible, then try again.',
      moveCloser: 'Move closer to the camera and try again.',
      alreadyCheckedIn: 'You are already checked in. Check out before checking in again.',
      checkoutRequired: 'You need to check in before you can check out.',
      alreadyCheckedOut: 'You are already checked out.',
      qrExpired: 'This QR session has expired. Scan the QR code again.',
      outsideGeofence: 'You are outside the permitted attendance area.',
      cameraPermission: 'Allow camera access to continue.',
      cameraUnavailable: 'Camera is unavailable. Open this link in Safari or Chrome and try again.',
      secureCamera: 'Camera access on phones requires a secure HTTPS connection.',
      network: 'Network error. Check that the attendance server is running and try again.',
      verification: 'Face verification failed. Please try again.'
    }
  },
  km: {
    title: 'វត្តមានបុគ្គលិក', subtitle: 'ជ្រើសរើសសកម្មភាពដើម្បីចាប់ផ្តើម', checkIn: 'ចូលធ្វើការ', checkOut: 'ចេញពីការងារ',
    guide: 'ដាក់មុខរបស់អ្នកនៅកណ្ដាលស៊ុម', cancel: 'បោះបង់', working: 'កំពុងផ្ទៀងផ្ទាត់…', success: 'បានកត់ត្រាវត្តមាន',
    retry: 'ព្យាយាមម្ដងទៀត', camera: 'អនុញ្ញាតឱ្យប្រើកាមេរ៉ាដើម្បីបន្ត', login: 'ចូលសម្រាប់អ្នកគ្រប់គ្រង',
    blinkPrompt: 'ព្រិចភ្នែកតាមធម្មជាតិ', turnLeftPrompt: 'បង្វិលក្បាលបន្តិចទៅខាងឆ្វេង', turnRightPrompt: 'បង្វិលក្បាលបន្តិចទៅខាងស្តាំ',
    errorTitle: 'មិនអាចបញ្ចប់ការកត់ត្រាវត្តមានបានទេ', errorFallback: 'សូមព្យាយាមម្ដងទៀត។ ប្រសិនបើបញ្ហានៅតែកើតឡើង សូមទាក់ទងអ្នកគ្រប់គ្រង។',
    errors: {
      liveness: 'ការផ្ទៀងផ្ទាត់មុខផ្ទាល់មិនបានជោគជ័យទេ។ សូមប្រើកាមេរ៉ាដោយផ្ទាល់ ហើយព្យាយាមម្ដងទៀត។',
      faceMatch: 'មិនស្គាល់មុខរបស់អ្នកទេ។ សូមឱ្យអ្នកគ្រប់គ្រងចុះឈ្មោះមុខរបស់អ្នក រួចព្យាយាមម្ដងទៀត។',
      oneFace: 'សូមឱ្យមានមនុស្សតែម្នាក់នៅក្នុងស៊ុម ហើយព្យាយាមម្ដងទៀត។',
      moveCloser: 'សូមចូលទៅជិតកាមេរ៉ាបន្តិច ហើយព្យាយាមម្ដងទៀត។',
      alreadyCheckedIn: 'អ្នកបានចូលធ្វើការរួចហើយ។ សូមចេញពីការងារសិន មុនពេលចូលធ្វើការម្ដងទៀត។',
      checkoutRequired: 'អ្នកត្រូវចូលធ្វើការជាមុនសិន ទើបអាចចេញពីការងារបាន។',
      alreadyCheckedOut: 'អ្នកបានចេញពីការងាររួចហើយ។',
      qrExpired: 'សម័យស្កេន QR នេះបានផុតកំណត់ហើយ។ សូមស្កេន QR ម្ដងទៀត។',
      outsideGeofence: 'អ្នកនៅក្រៅតំបន់ដែលអនុញ្ញាតឱ្យកត់ត្រាវត្តមាន។',
      cameraPermission: 'សូមអនុញ្ញាតឱ្យប្រើកាមេរ៉ា ដើម្បីបន្ត។',
      cameraUnavailable: 'មិនអាចប្រើកាមេរ៉ាបានទេ។ សូមបើកតំណនេះក្នុង Safari ឬ Chrome ហើយព្យាយាមម្ដងទៀត។',
      secureCamera: 'ការប្រើកាមេរ៉ាលើទូរស័ព្ទត្រូវការការតភ្ជាប់ HTTPS ដែលមានសុវត្ថិភាព។',
      network: 'មានបញ្ហាបណ្តាញ។ សូមពិនិត្យម៉ាស៊ីនមេវត្តមាន ហើយព្យាយាមម្ដងទៀត។',
      verification: 'ការផ្ទៀងផ្ទាត់មុខមិនបានជោគជ័យទេ។ សូមព្យាយាមម្ដងទៀត។'
    }
  }
}
